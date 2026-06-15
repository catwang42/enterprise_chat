from __future__ import annotations

import json
import logging

import pandas as pd
from langchain_core.prompts import ChatPromptTemplate

from app.apps.non_chat.comms_compass.config import DeprioritiseAgentConfig, ReportConfig
from app.apps.non_chat.comms_compass.recommendation.config import RecommendationConfig
from app.apps.non_chat.comms_compass.recommendation.utils import (
    sanitize_content_for_examples,
)

logger = logging.getLogger(__name__)

Config = RecommendationConfig


class DeprioritiseAgent:
    MIN_CONTENT_THRESHOLD = Config.DEPRIORITISE_MIN_CONTENT_THRESHOLD

    def __init__(self, country: str, vertical: str, product_offering: str):
        self.country = country
        self.vertical = vertical
        self.product_offering = product_offering

    def generate_insights(
        self, deprioritise_recommendations: pd.DataFrame, deprioritise_content: pd.DataFrame | None = None
    ) -> dict:
        if deprioritise_content is None or deprioritise_content.empty:
            logger.info("⚡ [Marketing AI - Energon] [DeprioritiseAgent] no content — skipping")
            return {"quadrant": "Deprioritise", "count": 0, "templates": [], "insights": {"anti_patterns": []}}

        deprioritise_content_with_opens = deprioritise_content[
            deprioritise_content["open_rate"].notna()
        ].copy()
        content_count = len(deprioritise_content_with_opens)

        if content_count < self.MIN_CONTENT_THRESHOLD:
            logger.info("⚡ [Marketing AI - Energon] [DeprioritiseAgent] content_count %d < threshold %d — skipping LLM",
                         content_count, self.MIN_CONTENT_THRESHOLD)
            templates = self._extract_templates(deprioritise_content)
            return {
                "quadrant": "Deprioritise",
                "count": len(deprioritise_content),
                "templates": templates,
                "insights": {"anti_patterns": [], "note": f"With only {content_count} messages within the 'Deprioritise' quadrant, there is insufficient data to make a meaningful and reliable analysis of anti-patterns."},
            }

        pitfalls = self._generate_pitfalls(deprioritise_content_with_opens)
        templates = self._extract_templates(deprioritise_content)
        return {
            "quadrant": "Deprioritise",
            "count": len(deprioritise_content),
            "templates": templates,
            "insights": {"anti_patterns": pitfalls},
            "llm_usage": getattr(self, "_llm_usage", None),
        }

    def _extract_templates(self, deprioritise_content: pd.DataFrame) -> list:
        deprioritise_content_sorted = deprioritise_content.sort_values("open_rate", ascending=True)
        templates_cols = ["template_id", "campaign_name", "push_title", "push_message", "sent_count", "open_rate"]
        available_cols = [col for col in templates_cols if col in deprioritise_content_sorted.columns]
        return deprioritise_content_sorted[available_cols].to_dict(orient="records")

    def _generate_pitfalls(self, deprioritise_content: pd.DataFrame) -> list:
        sample_size = min(DeprioritiseAgentConfig.SAMPLE_MAX, max(DeprioritiseAgentConfig.SAMPLE_MIN, len(deprioritise_content) // 2))
        worst_content = deprioritise_content.nsmallest(sample_size, "open_rate")
        logger.info(
            "⚡ [Marketing AI - Energon] [DeprioritiseAgent] pitfall extraction: "
            "total_content=%d fed_to_llm=%d (worst by open rate)",
            len(deprioritise_content), len(worst_content),
        )

        content_examples = []
        for _, row in worst_content.iterrows():
            content_examples.append({
                "push_title": sanitize_content_for_examples(str(row.get("push_title", ""))),
                "push_message": sanitize_content_for_examples(str(row.get("push_message", ""))),
                "value_proposition": row.get("value_proposition", "N/A"),
                "primary_tone": row.get("primary_tone", "N/A"),
                "open_rate": f"{row.get('open_rate', 0):.2%}",
                "sent_count": int(row.get("sent_count", 0)),
            })

        llm_result = self._analyze_with_llm(content_examples)
        pitfalls = llm_result.get("pitfalls", llm_result.get("anti_patterns", []))
        validated = []
        for pitfall in pitfalls:
            v = self._validate_pitfall_examples(pitfall, content_examples)
            if v:
                validated.append(v)
        return validated

    def _validate_pitfall_examples(self, pitfall: dict, content_examples: list) -> dict | None:
        examples = pitfall.get("examples", [])
        if not examples:
            return pitfall
        sanitized = []
        for ex in examples:
            s = sanitize_content_for_examples(str(ex))
            if s and len(s.strip()) >= 3:
                sanitized.append(s)
        if sanitized:
            pitfall_copy = pitfall.copy()
            pitfall_copy["examples"] = sanitized
            return pitfall_copy
        return None

    def _analyze_with_llm(self, content_examples: list) -> dict:
        from app.apps.non_chat.comms_compass.content_generation.llm_client import (
            get_comms_compass_llm,
        )

        prompt_template = ChatPromptTemplate.from_messages([
            ("system", """You are an expert marketing analyst. Identify THE TOP {max_pitfalls} PITFALLS in these low-performing push notifications.

For each pitfall: pattern name, why_it_doesnt_work, how_to_avoid (constructive guidance), examples (3-5 from actual content).

Return ONLY valid JSON:
{{
    "pitfalls": [
        {{
            "pattern": "Pitfall name",
            "why_it_doesnt_work": "Explanation",
            "how_to_avoid": "Constructive guidance",
            "examples": ["Actual content excerpt", "Another excerpt"]
        }}
    ]
}}"""),
            ("human", "Analyze these low-performing push notifications:\n\n{content_json}\n\nVertical: {vertical}\nCountry: {country}\nProduct: {product_offering}\n\nIdentify top {max_pitfalls} pitfalls. Extract ACTUAL content for examples."),
        ])
        try:
            from app.apps.non_chat.comms_compass.content_generation.llm_client import (
                extract_llm_text,
            )

            llm = get_comms_compass_llm(
                model=ReportConfig.MODEL,
                temperature=ReportConfig.TEMPERATURE,
                max_tokens=ReportConfig.MAX_TOKENS,
                timeout=ReportConfig.TIMEOUT,
            )
            chain = prompt_template | llm
            response = chain.invoke({
                "content_json": json.dumps(content_examples, indent=2),
                "vertical": self.vertical,
                "country": self.country,
                "product_offering": self.product_offering,
                "max_pitfalls": Config.DEPRIORITISE_MAX_PITFALLS,
            })
            from app.apps.non_chat.comms_compass.content_generation.llm_client import (
                extract_llm_usage,
            )
            self._llm_usage = extract_llm_usage(response, model=ReportConfig.MODEL)
            text = extract_llm_text(response)
            result = json.loads(text)
            return {"anti_patterns": result.get("pitfalls", result.get("anti_patterns", []))}
        except Exception:
            logger.exception("⚡ [Marketing AI - Energon] [DeprioritiseAgent] LLM call failed")
            return {"anti_patterns": []}
