from __future__ import annotations

import logging

import pandas as pd

from app.apps.non_chat.comms_compass.recommendation.config import RecommendationConfig

logger = logging.getLogger(__name__)

Config = RecommendationConfig


class BoostAgent:
    MIN_CONTENT_THRESHOLD = Config.BOOST_MIN_CONTENT_THRESHOLD

    def __init__(self, country: str, vertical: str, product_offering: str):
        self.country = country
        self.vertical = vertical
        self.product_offering = product_offering

    def generate_insights(
        self,
        boost_recommendations: pd.DataFrame,
        boost_content: pd.DataFrame | None = None,
    ) -> dict:
        templates = []
        content_count = 0
        if boost_content is not None and not boost_content.empty:
            content_count = len(boost_content)
            boost_content_sorted = boost_content.sort_values("sent_count", ascending=False)
            templates_cols = [
                "template_id",
                "campaign_name",
                "push_title",
                "push_message",
                "sent_count",
                "open_rate",
            ]
            available_cols = [c for c in templates_cols if c in boost_content_sorted.columns]
            templates = boost_content_sorted[available_cols].to_dict(orient="records")

        if boost_recommendations.empty:
            logger.info("⚡ [Marketing AI - Energon] [BoostAgent] recommendations empty — skipping LLM")
            return {
                "quadrant": "Boost",
                "count": content_count,
                "templates": templates,
                "insights": {"suggested_combinations": []},
            }

        if content_count < self.MIN_CONTENT_THRESHOLD:
            logger.info("⚡ [Marketing AI - Energon] [BoostAgent] content_count %d < threshold %d — skipping LLM", content_count, self.MIN_CONTENT_THRESHOLD)
            return {
                "quadrant": "Boost",
                "count": content_count,
                "templates": templates,
                "insights": {
                    "suggested_combinations": [],
                    "note": f"With only {content_count} messages within the 'Boost' quadrant, there is insufficient data to make a meaningful and reliable analysis of suggested combinations.",
                },
            }

        logger.info("⚡ [Marketing AI - Energon] [BoostAgent] starting analysis: content_count=%d", content_count)
        suggested_combinations = self._extract_winning_formulas_per_segment(boost_recommendations)
        total_combos = sum(len(s.get("combinations", [])) for s in suggested_combinations)
        logger.info(
            "⚡ [Marketing AI - Energon] [BoostAgent] complete: "
            "total_content=%d segments=%d total_combinations=%d",
            content_count, len(suggested_combinations), total_combos,
        )
        return {
            "quadrant": "Boost",
            "count": content_count,
            "templates": templates,
            "insights": {"suggested_combinations": suggested_combinations},
        }

    def _extract_winning_formulas_per_segment(
        self, boost_recommendations: pd.DataFrame
    ) -> list[dict]:
        if boost_recommendations.empty:
            return []

        if "user_segment_type" not in boost_recommendations.columns:
            return []

        suggested_combinations = []
        top_n = Config.BOOST_TOP_N_WINNING_COMBOS_PER_SEGMENT

        for segment_type, segment_df in boost_recommendations.groupby("user_segment_type"):
            top = segment_df.sort_values("open_rate", ascending=False)
            if top_n is not None:
                top = top.head(top_n)
            segment_combinations = []
            for _, row in top.iterrows():
                segment_combinations.append({
                    "value_proposition": str(row.get("value_proposition", "")),
                    "primary_tone": str(row.get("primary_tone", "")),
                    "promo_type": str(row.get("promo_type", "no_promo")),
                    "open_rate": float(row["open_rate"]) if pd.notna(row.get("open_rate")) else 0.0,
                    "sent_count": int(row["sent_count"]) if pd.notna(row.get("sent_count")) else 0,
                    "opened_count": int(row["opened_count"]) if pd.notna(row.get("opened_count")) else 0,
                    "variants": [],
                })
            if segment_combinations:
                suggested_combinations.append({
                    "user_segment_type": segment_type,
                    "combinations": segment_combinations,
                })
        return suggested_combinations
