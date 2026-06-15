from __future__ import annotations

import json
import logging

import pandas as pd
from langchain_core.prompts import ChatPromptTemplate

from app.apps.non_chat.comms_compass.config import ContinueAgentConfig, ReportConfig
from app.apps.non_chat.comms_compass.recommendation.config import RecommendationConfig

logger = logging.getLogger(__name__)

Config = RecommendationConfig


class ContinueAgent:
    MIN_CONTENT_THRESHOLD = Config.CONTINUE_MIN_CONTENT_THRESHOLD

    def __init__(self, country: str, vertical: str, product_offering: str):
        self.country = country
        self.vertical = vertical
        self.product_offering = product_offering

    def generate_insights(self, continue_recommendations: pd.DataFrame, continue_content: pd.DataFrame | None = None) -> dict:
        templates = []
        content_count = 0
        if continue_content is not None and not continue_content.empty:
            content_count = len(continue_content)
            continue_content_sorted = continue_content.sort_values("open_rate", ascending=False)
            templates_cols = ["template_id", "campaign_name", "push_title", "push_message", "sent_count", "open_rate"]
            available_cols = [col for col in templates_cols if col in continue_content_sorted.columns]
            templates = continue_content_sorted[available_cols].to_dict(orient="records")

        if continue_recommendations.empty:
            logger.info("⚡ [Marketing AI - Energon] [ContinueAgent] recommendations empty — skipping LLM")
            return {
                "quadrant": "Continue",
                "count": content_count,
                "templates": templates,
                "insights": {"success_patterns": []},
                "winning_formulas": [],
            }

        if content_count < self.MIN_CONTENT_THRESHOLD:
            logger.info("⚡ [Marketing AI - Energon] [ContinueAgent] content_count %d < threshold %d — skipping LLM",
                         content_count, self.MIN_CONTENT_THRESHOLD)
            return {
                "quadrant": "Continue",
                "count": content_count,
                "templates": templates,
                "insights": {
                    "success_patterns": [],
                    "note": f"With only {content_count} messages within the 'Continue' quadrant, there is insufficient data to make a meaningful and reliable analysis of success patterns and content variants.",
                },
                "winning_formulas": [],
            }

        df_for_patterns = continue_content if continue_content is not None and not continue_content.empty else continue_recommendations
        success_patterns = self._generate_success_patterns(df_for_patterns)
        winning_formulas = self._extract_winning_formulas(
            continue_recommendations if not continue_recommendations.empty else df_for_patterns
        )
        return {
            "quadrant": "Continue",
            "count": content_count,
            "templates": templates,
            "insights": {"success_patterns": success_patterns},
            "winning_formulas": winning_formulas,
            "llm_usage": getattr(self, "_llm_usage", None),
        }

    def _extract_winning_formulas(self, continue_df: pd.DataFrame) -> list[dict]:
        if continue_df.empty:
            return []
        top_count = Config.CONTINUE_TOP_N_WINNING_COMBOS
        top = continue_df.sort_values("open_rate", ascending=False)
        if top_count is not None:
            top = top.head(top_count)
        formulas = []
        for _, row in top.iterrows():
            formulas.append({
                "value_proposition": str(row.get("value_proposition", "")),
                "primary_tone": str(row.get("primary_tone", "")),
                "promo_type": str(row.get("promo_type", "no_promo")),
                "open_rate": float(row.get("open_rate", 0)) if pd.notna(row.get("open_rate")) else 0.0,
                "sent_count": int(row.get("sent_count", 0)) if pd.notna(row.get("sent_count")) else 0,
                "variants": [],
            })
        return formulas

    def _generate_success_patterns(self, continue_df: pd.DataFrame) -> list:
        if continue_df.empty:
            return []

        top_pct = ContinueAgentConfig.TOP_PCT_FOR_PATTERN_EXTRACTION
        max_rows = ContinueAgentConfig.MAX_ROWS_FOR_PATTERN_EXTRACTION

        continue_sorted = continue_df.sort_values("open_rate", ascending=False)

        # Percentile filter: keep rows above the (100 - top_pct) percentile
        if 0 < top_pct < 100 and "open_rate" in continue_sorted.columns:
            threshold = continue_sorted["open_rate"].quantile((100 - top_pct) / 100)
            continue_sorted = continue_sorted[continue_sorted["open_rate"] >= threshold]
        after_pct_filter = len(continue_sorted)

        # Apply cap to avoid blowing up LLM context
        continue_sorted = continue_sorted.head(max_rows)

        logger.info(
            "⚡ [Marketing AI - Energon] [ContinueAgent] pattern extraction: "
            "total_content=%d top_pct=%.0f%% after_pct_filter=%d fed_to_llm=%d (max_rows=%d)",
            len(continue_df), top_pct, after_pct_filter, len(continue_sorted), max_rows,
        )

        context = self._prepare_context_for_patterns(continue_sorted)
        return self._analyze_patterns_with_llm(context)

    def _prepare_context_for_patterns(self, continue_df: pd.DataFrame) -> str:
        context_parts = [
            "## CONTINUE QUADRANT CONTENT",
            "(High sent volume AND high open rate - proven star performers)\n",
        ]
        for idx, (_, row) in enumerate(continue_df.iterrows(), 1):
            context_parts.append(f"### Content #{idx}")
            context_parts.append(f"**Title:** {row.get('push_title', 'N/A')}")
            context_parts.append(f"**Message:** {row.get('push_message', 'N/A')}")
            context_parts.append(f"**Sent:** {row.get('sent_count', 0):,.0f} | **Open Rate:** {row.get('open_rate', 0):.2%}")
            if "value_proposition" in row:
                context_parts.append(f"**Value Prop:** {row.get('value_proposition', 'N/A')} | **Tone:** {row.get('primary_tone', 'N/A')}")
            context_parts.append("")
        return "\n".join(context_parts)

    def _analyze_patterns_with_llm(self, context: str) -> list:
        from app.apps.non_chat.comms_compass.content_generation.llm_client import (
            get_comms_compass_llm,
        )

        prompt = ChatPromptTemplate.from_template("""
You are a senior data scientist analyzing marketing communications data.

{context}

Identify NO MORE THAN {max_patterns} success patterns. For each: pattern name, evidence, how to replicate.

Country: {country}
Vertical: {vertical}
Product: {product_offering}

Respond with ONLY valid JSON:
{{
    "success_patterns": [
        {{
            "pattern": "Brief name",
            "what_works": "Explanation",
            "examples": ["Quote from content", "Another quote"],
            "how_to_replicate": "Actionable guidance"
        }}
    ]
}}
""")
        try:
            from app.apps.non_chat.comms_compass.content_generation.llm_client import (
                extract_llm_text,
                extract_llm_usage,
            )
            llm = get_comms_compass_llm(
                model=ReportConfig.MODEL,
                temperature=ReportConfig.TEMPERATURE,
                max_tokens=ReportConfig.MAX_TOKENS,
                timeout=ReportConfig.TIMEOUT,
            )
            chain = prompt | llm
            response = chain.invoke({
                "context": context,
                "country": self.country,
                "vertical": self.vertical,
                "product_offering": self.product_offering,
                "max_patterns": Config.CONTINUE_MAX_SUCCESS_PATTERNS,
            })
            self._llm_usage = extract_llm_usage(response, model=ReportConfig.MODEL)
            text = extract_llm_text(response)
            parsed = json.loads(text)
            return parsed.get("success_patterns", [])
        except Exception:
            logger.exception("⚡ [Marketing AI - Energon] [ContinueAgent] LLM call failed")
            return []
