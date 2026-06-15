from __future__ import annotations

import json
import logging

import pandas as pd
from langchain_core.prompts import ChatPromptTemplate

from app.apps.non_chat.comms_compass.config import ReportConfig
from app.apps.non_chat.comms_compass.recommendation.config import RecommendationConfig

logger = logging.getLogger(__name__)

Config = RecommendationConfig


class AmplifyAgent:
    MIN_CONTENT_THRESHOLD = Config.AMPLIFY_MIN_CONTENT_THRESHOLD

    def __init__(self, country: str, vertical: str, product_offering: str):
        self.country = country
        self.vertical = vertical
        self.product_offering = product_offering

    def generate_insights(self, amplify_recommendations: pd.DataFrame, amplify_content: pd.DataFrame | None = None) -> dict:
        templates = []
        content_count = 0
        if amplify_content is not None and not amplify_content.empty:
            content_count = len(amplify_content)
            templates_cols = ["template_id", "campaign_name", "push_title", "push_message", "sent_count", "open_rate"]
            available_cols = [col for col in templates_cols if col in amplify_content.columns]
            templates = amplify_content[available_cols].to_dict(orient="records")

        if amplify_recommendations.empty:
            logger.info("⚡ [Marketing AI - Energon] [AmplifyAgent] recommendations empty — skipping LLM")
            return {
                "quadrant": "Amplify",
                "count": content_count,
                "templates": templates,
                "insights": {"success_patterns": [], "scale_up_opportunities": []},
            }

        amplify_sorted = amplify_recommendations.sort_values("sent_count", ascending=False)
        top_scale_opportunities = amplify_sorted[["push_title", "push_message", "sent_count", "open_rate"]].head(
            Config.AMPLIFY_TOP_SCALE_UP_COUNT
        ).to_dict(orient="records")

        if content_count < self.MIN_CONTENT_THRESHOLD:
            logger.info("⚡ [Marketing AI - Energon] [AmplifyAgent] content_count %d < threshold %d — skipping LLM",
                         content_count, self.MIN_CONTENT_THRESHOLD)
            return {
                "quadrant": "Amplify",
                "count": content_count,
                "templates": templates,
                "insights": {
                    "success_patterns": [],
                    "scale_up_opportunities": top_scale_opportunities,
                    "note": f"With only {content_count} messages within the 'Amplify' quadrant, there is insufficient data to make a meaningful and reliable analysis of success patterns.",
                },
            }

        logger.info(
            "⚡ [Marketing AI - Energon] [AmplifyAgent] pattern extraction: "
            "total_content=%d fed_to_llm=%d",
            content_count, len(amplify_sorted),
        )
        context = self._prepare_context(amplify_sorted)
        llm_insights = self._analyze_with_llm(context)

        return {
            "quadrant": "Amplify",
            "count": content_count,
            "templates": templates,
            "insights": {
                "success_patterns": llm_insights.get("success_patterns", []),
                "scale_up_opportunities": top_scale_opportunities,
            },
            "llm_usage": getattr(self, "_llm_usage", None),
        }

    def _prepare_context(self, amplify_df: pd.DataFrame) -> str:
        context_parts = [
            "## AMPLIFY QUADRANT CONTENT",
            "(Low sent volume but HIGH open rate - hidden gems to scale up)\n",
        ]
        for idx, (_, row) in enumerate(amplify_df.iterrows(), 1):
            context_parts.append(f"### Content #{idx}")
            context_parts.append(f"**Title:** {row.get('push_title', 'N/A')}")
            context_parts.append(f"**Message:** {row.get('push_message', 'N/A')}")
            context_parts.append(f"**Sent:** {row.get('sent_count', 0):,.0f} | **Open Rate:** {row.get('open_rate', 0):.2%}")
            context_parts.append(f"**Value Prop:** {row.get('value_proposition', 'N/A')} | **Tone:** {row.get('primary_tone', 'N/A')}\n")
        return "\n".join(context_parts)

    def _analyze_with_llm(self, context: str) -> dict:
        from app.apps.non_chat.comms_compass.content_generation.llm_client import (
            get_comms_compass_llm,
        )

        max_patterns = Config.AMPLIFY_MAX_SUCCESS_PATTERNS
        prompt = ChatPromptTemplate.from_template("""
You are a senior data scientist analyzing marketing communications data for push notifications.

{context}

Identify up to {max_patterns} success patterns. For each: pattern name, evidence (examples), how to replicate.

Country: {country}
Vertical: {vertical}
Product: {product_offering}

Respond with ONLY valid JSON:
{{
    "success_patterns": [
        {{
            "pattern": "Brief name",
            "what_works": "Explanation",
            "examples": ["Direct quote", "Another quote"],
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
                "max_patterns": max_patterns,
            })
            self._llm_usage = extract_llm_usage(response, model=ReportConfig.MODEL)
            text = extract_llm_text(response)
            parsed = json.loads(text)
            return {"success_patterns": parsed.get("success_patterns", [])}
        except Exception:
            logger.exception("⚡ [Marketing AI - Energon] [AmplifyAgent] LLM call failed")
            return {"success_patterns": []}
