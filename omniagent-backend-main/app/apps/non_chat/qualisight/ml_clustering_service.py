"""
UMAP + HDBSCAN clustering pipeline for QualiSight.

- embedding-based vectorization
- UMAP dimensionality reduction
- HDBSCAN density clustering
"""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from html import escape
from typing import Any

import numpy as np
import pandas as pd
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai.embeddings import OpenAIEmbeddings
from llm_kit.langchain.model import ChatEnterpriseGPT

from app.apps.non_chat.qualisight.types import QualiSightBookingRecord
from app.core.config import app_config, logger

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "was",
    "were",
    "with",
}

class QualiSightMLClusteringService:
    """Embedding-based clustering service for QualiSight."""

    def __init__(self) -> None:
        self._embeddings_client = self._build_embeddings_client()
        self._cluster_labeling_chain = self._build_cluster_labeling_chain()

    def _build_embeddings_client(self) -> OpenAIEmbeddings:
        if not app_config.enterprisegpt_api_key:
            raise RuntimeError("ENTERPRISEGPT API key is required for ML clustering")

        endpoint = (app_config.enterprisegpt_endpoint or "").rstrip("/")
        if not endpoint:
            raise RuntimeError("ENTERPRISEGPT endpoint is required for ML clustering")

        # Match legacy behavior: OpenAI-compatible endpoint with /v1 suffix.
        return OpenAIEmbeddings(
            model="text-embedding-3-small",
            openai_api_key=app_config.enterprisegpt_api_key,
            openai_api_base=f"{endpoint}/v1",
        )

    def _build_cluster_labeling_chain(self):
        try:
            model_name = "openai/gpt-5.4-mini"
            llm = ChatEnterpriseGPT.with_unified_api(
                enterprisegpt_env=app_config.environment,
                api_key=app_config.enterprisegpt_api_key,
                model_name=model_name,
            )
            prompt = ChatPromptTemplate.from_messages(
                [
                    (
                        "system",
                        "You are a qualitative insights analyst. "
                        "Given clustered customer feedback, generate business-usable labels and actionable insights. "
                        "Return valid JSON only.",
                    ),
                    (
                        "user",
                        "Generate labels and insights for these clusters.\n\n"
                        "Output schema (JSON only):\n"
                        "{{\n"
                        '  "clusters": [\n'
                        "    {{\n"
                        '      "cluster_id": <int>,\n'
                        '      "label": "<2-5 words title case>",\n'
                        '      "insight": "<1-2 sentences with evidence and implication>",\n'
                        '      "keywords": ["<keyword1>", "<keyword2>", "<keyword3>"]\n'
                        "    }}\n"
                        "  ],\n"
                        '  "overall_insights": ["<insight bullet 1>", "<insight bullet 2>", "<insight bullet 3>", "..."],\n'
                        '  "key_insights_html": "<html snippet with <ul><li>...</li></ul> and optional short <p> paragraph>"\n'
                        "}}\n\n"
                        "Rules:\n"
                        "- Return 4 to 6 overall_insights bullets.\n"
                        "- Keep labels specific and non-generic.\n"
                        "- Each cluster insight should include: (a) what users say, (b) likely pain point/theme, (c) practical next step.\n"
                        "- Prefer concrete wording from sample messages; do not fabricate facts.\n"
                        "- Ensure keywords are lowercase tokens.\n"
                        "- Every cluster_id in input must appear in output.\n"
                        "- Keep each overall insight to <= 35 words.\n"
                        "- key_insights_html must be safe plain HTML only (p/ul/li/strong/em tags), no script/style.\n"
                        "- Do not include markdown fences.\n\n"
                        "Clusters:\n{clusters_payload}",
                    ),
                ]
            )
            return prompt | llm
        except Exception as exc:  # noqa: BLE001
            logger.warning("QualiSight LLM labeling init failed: %s", exc)
            return None

    def _preprocess(self, records: list[QualiSightBookingRecord]) -> pd.DataFrame:
        rows = []
        for record in records:
            message = (record.feedback_text or "").strip()
            if not message:
                continue
            rows.append(
                {
                    "booking_code": record.booking_code,
                    "message": message,
                    "feedback_source": record.feedback_source or "unknown",
                    "created_at": record.created_at,
                    "metadata": record.metadata or {},
                }
            )
        df = pd.DataFrame(rows)
        if df.empty:
            return df

        df["message"] = (
            df["message"]
            .astype(str)
            .str.strip()
            .str.replace(r"\s+", " ", regex=True)
        )
        df = df[df["message"].str.len() > 3].copy()
        df = df.drop_duplicates(subset=["message"], keep="last").reset_index(drop=True)
        return df

    def _embed(self, texts: list[str]) -> np.ndarray:
        vectors = self._embeddings_client.embed_documents(texts)
        return np.asarray(vectors, dtype=np.float32)

    def _cluster_embeddings(
        self,
        embeddings: np.ndarray,
        granularity: str | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        try:
            from hdbscan import HDBSCAN
            from umap import UMAP
        except Exception as exc:
            raise RuntimeError(
                "Missing clustering dependencies. Please install: umap-learn, hdbscan"
            ) from exc

        sample_size = embeddings.shape[0]
        if sample_size < 5:
            # Too few points for stable UMAP/HDBSCAN behavior.
            labels = np.zeros(sample_size, dtype=int)
            return embeddings, labels

        n_neighbors = min(15, max(5, sample_size - 1))
        n_components = 5 if sample_size > 50 else 3
        reducer = UMAP(
            n_neighbors=n_neighbors,
            n_components=n_components,
            min_dist=0.1,
            spread=0.8,
            metric="cosine",
            random_state=42,
        )
        reduced = reducer.fit_transform(embeddings)

        # Parameter search instead of a single fixed setup.
        # This avoids "balanced" collapsing into oversized clusters on large datasets.
        granularity_key = (granularity or "balanced").lower()
        if granularity_key == "fine":
            base_size = max(3, min(20, math.ceil(sample_size * 0.015)))
            min_size_candidates = sorted(
                {
                    max(3, base_size - 2),
                    max(3, base_size),
                    max(3, base_size + 2),
                }
            )
            min_samples_candidates = [2, 3]
            epsilon_candidates = [0.03, 0.05, 0.08]
            target_clusters = (10, 50)
        elif granularity_key == "coarse":
            base_size = max(12, min(45, math.ceil(sample_size * 0.045)))
            min_size_candidates = sorted(
                {
                    max(6, base_size - 4),
                    max(6, base_size),
                    max(6, base_size + 4),
                }
            )
            min_samples_candidates = [3, 4]
            epsilon_candidates = [0.1, 0.15, 0.2]
            target_clusters = (3, 12)
        else:
            # Balanced: calibrated to be finer than previous 3% fixed threshold.
            base_size = max(7, min(28, math.ceil(sample_size * 0.022)))
            min_size_candidates = sorted(
                {
                    max(5, base_size - 3),
                    max(5, base_size),
                    max(5, base_size + 3),
                }
            )
            min_samples_candidates = [3, 4]
            epsilon_candidates = [0.05, 0.08, 0.1]
            target_clusters = (6, 25)

        best_labels: np.ndarray | None = None
        best_score = float("-inf")
        best_meta: tuple[int, float, float] | None = None  # (n_clusters, noise_ratio, largest_share)

        for min_cluster_size in min_size_candidates:
            for min_samples in min_samples_candidates:
                for epsilon in epsilon_candidates:
                    try:
                        clusterer = HDBSCAN(
                            min_cluster_size=min_cluster_size,
                            min_samples=min_samples,
                            cluster_selection_epsilon=epsilon,
                            cluster_selection_method="eom",
                            prediction_data=False,
                        )
                        candidate_labels = clusterer.fit_predict(reduced)
                    except Exception:  # noqa: BLE001
                        continue

                    n_clusters = len(set(candidate_labels)) - (1 if -1 in candidate_labels else 0)
                    if n_clusters <= 0:
                        continue
                    noise_ratio = float(np.mean(candidate_labels == -1))
                    if noise_ratio > 0.85:
                        continue

                    cluster_sizes = [
                        int(np.sum(candidate_labels == label))
                        for label in set(candidate_labels)
                        if label != -1
                    ]
                    if not cluster_sizes:
                        continue
                    largest_share = max(cluster_sizes) / sample_size

                    min_target, max_target = target_clusters
                    if n_clusters < min_target:
                        cluster_count_score = max(0.0, n_clusters / max(min_target, 1))
                    elif n_clusters > max_target:
                        cluster_count_score = max(0.0, max_target / max(n_clusters, 1))
                    else:
                        cluster_count_score = 1.0

                    score = (
                        (1.0 - noise_ratio) * 0.50
                        + cluster_count_score * 0.35
                        + (1.0 - largest_share) * 0.15
                    )

                    if score > best_score:
                        best_score = score
                        best_labels = candidate_labels
                        best_meta = (n_clusters, noise_ratio, largest_share)

        labels = best_labels if best_labels is not None else np.zeros(sample_size, dtype=int)
        if best_meta is not None:
            logger.info(
                "QualiSight clustering selected granularity=%s clusters=%s noise=%.2f largest_share=%.2f",
                granularity_key,
                best_meta[0],
                best_meta[1],
                best_meta[2],
            )

        if np.all(labels == -1):
            # Fallback to one cluster if HDBSCAN marks everything as noise.
            labels = np.zeros(sample_size, dtype=int)

        return reduced, labels

    def _cluster_label_from_messages(self, cluster_messages: list[str]) -> str:
        counter: Counter[str] = Counter()
        for message in cluster_messages:
            tokens = re.findall(r"[A-Za-z0-9']+", message.lower())
            counter.update(token for token in tokens if len(token) >= 3 and token not in STOPWORDS)
        top = [token for token, _count in counter.most_common(3)]
        if not top:
            return "general_feedback"
        return "_".join(top)

    def _source_breakdown(self, sources: list[str]) -> dict[str, Any]:
        counts = Counter((source or "unknown").strip().lower() or "unknown" for source in sources)
        return {
            "sources": [{"source": source, "count": count} for source, count in counts.most_common()]
        }

    def _extract_text(self, response: Any) -> str:
        if hasattr(response, "content"):
            return str(response.content).strip()
        return str(response).strip()

    def _sanitize_json_payload(self, payload: str) -> str:
        stripped = payload.strip()
        if stripped.startswith("```"):
            stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
            stripped = re.sub(r"\s*```$", "", stripped)
        return stripped.strip()

    def _normalize_key_insights_html(self, text: str) -> str:
        """Normalize LLM text into readable HTML sections/lists."""
        cleaned = (text or "").strip()
        if not cleaned:
            return ""

        # If model already returned structured HTML, keep it.
        if re.search(r"<\s*(h3|ul|ol|li|p)\b", cleaned, flags=re.IGNORECASE):
            return cleaned

        lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
        if not lines:
            return f"<p>{escape(cleaned)}</p>"

        heading_aliases = {
            "main themes identified",
            "service insights",
            "key operational findings",
            "actionable recommendations",
        }

        parts: list[str] = []
        in_ul = False
        in_ol = False

        def close_lists() -> None:
            nonlocal in_ul, in_ol
            if in_ul:
                parts.append("</ul>")
                in_ul = False
            if in_ol:
                parts.append("</ol>")
                in_ol = False

        for raw_line in lines:
            line = raw_line.strip()
            line_lc = line.lower().rstrip(":")

            # Section headings
            if line_lc in heading_aliases:
                close_lists()
                parts.append(f"<h3>{escape(line.rstrip(':'))}</h3>")
                continue

            # Unordered bullets
            bullet_match = re.match(r"^(?:[-*•])\s+(.*)$", line)
            if bullet_match:
                if in_ol:
                    parts.append("</ol>")
                    in_ol = False
                if not in_ul:
                    parts.append("<ul>")
                    in_ul = True
                parts.append(f"<li>{escape(bullet_match.group(1).strip())}</li>")
                continue

            # Ordered items
            ordered_match = re.match(r"^\d+\.\s+(.*)$", line)
            if ordered_match:
                if in_ul:
                    parts.append("</ul>")
                    in_ul = False
                if not in_ol:
                    parts.append("<ol>")
                    in_ol = True
                parts.append(f"<li>{escape(ordered_match.group(1).strip())}</li>")
                continue

            # "Key: value" lines -> emphasize key
            key_value_match = re.match(r"^([A-Za-z][A-Za-z\s/&-]{1,40}):\s*(.+)$", line)
            if key_value_match:
                close_lists()
                key = escape(key_value_match.group(1).strip())
                value = escape(key_value_match.group(2).strip())
                parts.append(f"<p><strong>{key}:</strong> {value}</p>")
                continue

            # Default paragraph
            close_lists()
            parts.append(f"<p>{escape(line)}</p>")

        close_lists()
        return "\n".join(parts)

    def _fallback_overall_insights(self, clusters: list[dict[str, Any]]) -> list[str]:
        if not clusters:
            return []
        largest = max(clusters, key=lambda item: item.get("size", 0))
        return [
            f"Largest theme is '{largest.get('label', 'General Feedback')}' with {largest.get('size', 0)} messages.",
            "Use representative messages to validate root causes before actioning fixes.",
            "Track cluster size changes over time to monitor issue trend shifts.",
        ]

    def _generate_llm_cluster_insights(
        self,
        clusters_payload: list[dict[str, Any]],
    ) -> tuple[dict[int, dict[str, Any]], list[str], str | None]:
        if not clusters_payload or self._cluster_labeling_chain is None:
            return {}, [], None

        try:
            response = self._cluster_labeling_chain.invoke(
                {"clusters_payload": json.dumps(clusters_payload, ensure_ascii=True)}
            )
            content = self._sanitize_json_payload(self._extract_text(response))
            parsed = json.loads(content)
            cluster_map: dict[int, dict[str, Any]] = {}

            for item in parsed.get("clusters", []):
                if not isinstance(item, dict):
                    continue
                cluster_id_raw = item.get("cluster_id")
                if not isinstance(cluster_id_raw, int):
                    continue
                label = str(item.get("label") or "").strip()
                insight = str(item.get("insight") or "").strip()
                keywords_raw = item.get("keywords") or []
                keywords = [
                    str(keyword).strip().lower()
                    for keyword in keywords_raw
                    if str(keyword).strip()
                ][:5]
                if not label:
                    continue
                cluster_map[cluster_id_raw] = {
                    "label": label,
                    "insight": insight,
                    "keywords": keywords,
                }

            overall_raw = parsed.get("overall_insights") or []
            overall = [str(item).strip() for item in overall_raw if str(item).strip()][:5]
            key_insights_html_raw = parsed.get("key_insights_html")
            key_insights_html = (
                self._normalize_key_insights_html(str(key_insights_html_raw).strip())
                if isinstance(key_insights_html_raw, str) and str(key_insights_html_raw).strip()
                else None
            )
            return cluster_map, overall, key_insights_html
        except Exception as exc:  # noqa: BLE001
            logger.warning("QualiSight LLM label generation failed; using fallback labels: %s", exc)
            return {}, [], None

    def _generate_detailed_key_insights_html(
        self,
        total_messages: int,
        noise_count: int,
        clusters: list[dict[str, Any]],
    ) -> str | None:
        """Generate key insights using HTML-first structure."""
        if not clusters or total_messages <= 0:
            return None
        try:
            insights_model = os.getenv(
                "QUALISIGHT_CLUSTER_INSIGHTS_MODEL",
                "aws/us.anthropic.claude-sonnet-4-20250514-v1:0",
            )
            insights_llm = ChatEnterpriseGPT.with_unified_api(
                enterprisegpt_env=app_config.environment,
                api_key=app_config.enterprisegpt_api_key,
                model_name=insights_model,
            )

            sorted_clusters = sorted(
                clusters,
                key=lambda item: int(item.get("size") or 0),
                reverse=True,
            )
            top_clusters = sorted_clusters[:5]
            cluster_distribution_lines: list[str] = []
            sample_messages: list[str] = []

            for cluster in top_clusters:
                cluster_size = int(cluster.get("size") or 0)
                if cluster_size <= 0:
                    continue
                label = str(cluster.get("label") or "Unknown Theme").strip()
                percentage = (cluster_size / total_messages) * 100
                cluster_distribution_lines.append(
                    f"- {label}: {cluster_size} messages ({percentage:.1f}%)"
                )

                representative_messages = cluster.get("representative_messages") or []
                for msg in representative_messages[:3]:
                    if not isinstance(msg, dict):
                        continue
                    text = str(msg.get("text") or msg.get("message") or "").strip()
                    if text:
                        sample_messages.append(text)

            all_cluster_labels = ", ".join(
                str(cluster.get("label") or "").strip()
                for cluster in sorted_clusters
                if str(cluster.get("label") or "").strip()
            )
            sampled_messages_block = "\n".join(
                [
                    (
                        f"- {msg[:150]}..."
                        if len(msg) > 150
                        else f"- {msg}"
                    )
                    for msg in sample_messages[:10]
                ]
            )
            if not sampled_messages_block:
                sampled_messages_block = "- No representative messages available."

            key_insights_prompt = f"""
Analyze the following customer feedback clustering results and provide a well-structured key insights summary.

IMPORTANT FORMATTING REQUIREMENTS:
- Use clear HTML-style formatting with proper headings
- Structure content in distinct, scannable sections
- Use bullet points and numbered lists where appropriate
- Ensure each section is clearly separated
- Make the content easy to read and actionable

Dataset Overview:
- Total messages analyzed: {total_messages:,}
- Clusters identified: {len(sorted_clusters)}
- Noise/uncategorized: {noise_count} messages ({(noise_count / total_messages) * 100:.1f}%)

Top Cluster Distribution:
{chr(10).join(cluster_distribution_lines) if cluster_distribution_lines else "- Not available"}

Sample Feedback Messages:
{sampled_messages_block}

All Cluster Labels:
{all_cluster_labels or "Not available"}

Please provide a key insights summary with this EXACT structure:

<h3>Main Themes Identified</h3>
<p>[Describe the primary categories of customer feedback in 2-3 clear sentences]</p>
<ul>
<li>[Primary theme 1 with percentage]</li>
<li>[Primary theme 2 with percentage]</li>
<li>[Primary theme 3 with percentage]</li>
</ul>

<h3>Service Insights</h3>
<p>[What these clusters reveal about service quality and user experience in 2-3 sentences]</p>

<h3>Key Operational Findings</h3>
<ul>
<li><strong>Service Gaps:</strong> [Specific finding]</li>
<li><strong>User Experience:</strong> [Specific finding]</li>
</ul>

<h3>Actionable Recommendations</h3>
<ol>
<li><strong>[Priority 1]:</strong> [Specific action item]</li>
<li><strong>[Priority 2]:</strong> [Specific action item]</li>
<li><strong>[Priority 3]:</strong> [Specific action item]</li>
</ol>
Keep each section concise but informative. Use data-driven language and focus on actionable insights.
"""

            response = insights_llm.invoke(key_insights_prompt)
            insights = self._extract_text(response)
            if not insights:
                return None
            return self._normalize_key_insights_html(insights)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "QualiSight key insights generation failed; using fallback: %s",
                exc,
            )
            return None

    def run(self, records: list[QualiSightBookingRecord], granularity: str | None = None) -> dict[str, Any]:
        df = self._preprocess(records)
        if df.empty:
            return {
                "analysis_types": ["theme_frequency", "source_breakdown"],
                "input_records_count": len(records),
                "filtered_records_count": 0,
                "results": {
                    "theme_frequency": {"top_themes": []},
                    "source_breakdown": {"sources": []},
                    "clustering": {"clusters": [], "noise_count": 0},
                    "insights": {"overall_insights": []},
                },
            }

        logger.info("QualiSight ML clustering start: %s messages, granularity=%s", len(df), granularity)
        embeddings = self._embed(df["message"].tolist())
        reduced, labels = self._cluster_embeddings(embeddings, granularity=granularity)
        df["cluster_id"] = labels

        # 2D coordinates for visualization (use first 2 components of UMAP output)
        umap_2d = reduced[:, :2].astype(np.float64).tolist() if reduced.shape[1] >= 2 else []

        cluster_rows: list[dict[str, Any]] = []
        for cluster_id in sorted(cluster for cluster in df["cluster_id"].unique() if cluster != -1):
            group = df[df["cluster_id"] == cluster_id]
            cluster_messages = group["message"].tolist()
            count = len(group)
            top_tokens = [
                token
                for token, _count in Counter(
                    token
                    for message in cluster_messages
                    for token in re.findall(r"[A-Za-z0-9']+", message.lower())
                    if len(token) >= 3 and token not in STOPWORDS
                ).most_common(5)
            ]
            rep_messages = []
            for _, row in group.head(10).iterrows():
                display_text = str(row.get("message") or "").strip()
                metadata = row.get("metadata") or {}
                original = metadata.get("original_message")
                original_str = (original or "").strip() if original else ""
                if original_str and display_text and display_text != original_str:
                    msg_for_display = original_str
                    translated_for_display = display_text
                else:
                    msg_for_display = display_text
                    translated_for_display = None
                rep_messages.append({
                    "text": msg_for_display,
                    "message": msg_for_display,
                    "translated_message": translated_for_display,
                    "booking_code": row.get("booking_code") or "",
                    "feedback_source": row.get("feedback_source") or "",
                    "created_at": str(row.get("created_at") or ""),
                })
            cluster_rows.append(
                {
                    "cluster_id": int(cluster_id),
                    "size": count,
                    "heuristic_label": self._cluster_label_from_messages(cluster_messages),
                    "top_tokens": top_tokens,
                    "representative_messages": rep_messages,
                }
            )

        # If all are mapped to noise in edge scenarios, build one synthetic theme.
        if not cluster_rows:
            synthetic_messages = df["message"].tolist()
            synthetic_label = self._cluster_label_from_messages(synthetic_messages)
            synthetic_top_tokens = [
                token
                for token, _count in Counter(
                    token
                    for message in synthetic_messages
                    for token in re.findall(r"[A-Za-z0-9']+", message.lower())
                    if len(token) >= 3 and token not in STOPWORDS
                ).most_common(5)
            ]
            rep_messages = []
            for _, row in df.head(10).iterrows():
                display_text = str(row.get("message") or "").strip()
                metadata = row.get("metadata") or {}
                original = metadata.get("original_message")
                original_str = (original or "").strip() if original else ""
                if original_str and display_text and display_text != original_str:
                    msg_for_display = original_str
                    translated_for_display = display_text
                else:
                    msg_for_display = display_text
                    translated_for_display = None
                rep_messages.append({
                    "text": msg_for_display,
                    "message": msg_for_display,
                    "translated_message": translated_for_display,
                    "booking_code": row.get("booking_code") or "",
                    "feedback_source": row.get("feedback_source") or "",
                    "created_at": str(row.get("created_at") or ""),
                })
            cluster_rows = [
                {
                    "cluster_id": 0,
                    "size": len(df),
                    "heuristic_label": synthetic_label,
                    "top_tokens": synthetic_top_tokens,
                    "representative_messages": rep_messages,
                }
            ]

        llm_payload = [
            {
                "cluster_id": cluster["cluster_id"],
                "size": cluster["size"],
                "keywords": cluster.get("top_tokens", []),
                "sample_messages": [
                    msg.get("text", "")
                    for msg in cluster.get("representative_messages", [])[:10]
                    if msg.get("text")
                ],
            }
            for cluster in cluster_rows
        ]
        llm_cluster_map, overall_insights, key_insights_html = self._generate_llm_cluster_insights(
            llm_payload
        )

        clusters: list[dict[str, Any]] = []
        top_themes: list[dict[str, Any]] = []
        for cluster in cluster_rows:
            cluster_id = int(cluster["cluster_id"])
            llm_cluster = llm_cluster_map.get(cluster_id, {})
            final_label = (
                llm_cluster.get("label")
                or str(cluster.get("heuristic_label", "general_feedback")).replace("_", " ").title()
            )
            final_insight = llm_cluster.get("insight") or (
                f"Feedback in this cluster is primarily about {', '.join(cluster.get('top_tokens', [])[:3]) or 'general service quality'}."
            )
            final_keywords = llm_cluster.get("keywords") or cluster.get("top_tokens", [])

            clusters.append(
                {
                    "cluster_id": cluster_id,
                    "label": final_label,
                    "size": int(cluster["size"]),
                    "insight": final_insight,
                    "top_tokens": final_keywords,
                    "representative_messages": cluster["representative_messages"],
                }
            )
            top_themes.append({"theme": final_label, "count": int(cluster["size"])})

        top_themes.sort(key=lambda x: x["count"], reverse=True)
        noise_count = int((df["cluster_id"] == -1).sum())
        detailed_key_insights_html = self._generate_detailed_key_insights_html(
            total_messages=len(df),
            noise_count=noise_count,
            clusters=clusters,
        )

        # Build visualization data for interactive cluster scatter plot
        cluster_id_to_label = {c["cluster_id"]: c["label"] for c in clusters}
        max_cid = max(cluster_id_to_label.keys(), default=0)
        cluster_labels_text = [
            cluster_id_to_label.get(i, "Uncategorized" if i == -1 else f"Cluster {i}")
            for i in range(max_cid + 1)
        ]
        cluster_labels_list = labels.tolist() if hasattr(labels, "tolist") else list(labels)
        visualization_messages = []
        for idx, row in df.iterrows():
            cid = int(row.get("cluster_id", -1))
            msg = str(row.get("message", "") or "").strip()
            visualization_messages.append({
                "message": msg[:500] if msg else "",
                "booking_code": str(row.get("booking_code", "") or ""),
                "feedback_source": str(row.get("feedback_source", "") or ""),
                "created_at": str(row.get("created_at", "") or ""),
            })

        results = {
            "theme_frequency": {"top_themes": top_themes},
            "source_breakdown": self._source_breakdown(df["feedback_source"].tolist()),
            "clustering": {
                "clusters": clusters,
                "noise_count": noise_count,
            },
            "insights": {
                "overall_insights": overall_insights or self._fallback_overall_insights(clusters),
                "key_insights": detailed_key_insights_html or key_insights_html,
            },
            "_visualization": {
                "umap_embeddings": umap_2d,
                "cluster_labels": cluster_labels_list,
                "cluster_labels_text": cluster_labels_text,
                "visualization_messages": visualization_messages,
            } if umap_2d and len(umap_2d) == len(visualization_messages) else {},
        }

        return {
            "analysis_types": ["theme_frequency", "source_breakdown"],
            "input_records_count": len(records),
            "filtered_records_count": len(df),
            "results": results,
        }

def get_ml_clustering_service() -> QualiSightMLClusteringService:
    """Create ML clustering service on demand."""
    return QualiSightMLClusteringService()
