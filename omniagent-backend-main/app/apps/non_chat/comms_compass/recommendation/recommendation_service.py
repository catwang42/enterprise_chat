from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from app.apps.non_chat.comms_compass.recommendation.data_agent import DataAgent
from app.apps.non_chat.comms_compass.recommendation.quadrant_agents.amplify_agent import (
    AmplifyAgent,
)
from app.apps.non_chat.comms_compass.recommendation.quadrant_agents.boost_agent import (
    BoostAgent,
)
from app.apps.non_chat.comms_compass.recommendation.quadrant_agents.continue_agent import (
    ContinueAgent,
)
from app.apps.non_chat.comms_compass.recommendation.quadrant_agents.deprioritise_agent import (
    DeprioritiseAgent,
)

logger = logging.getLogger(__name__)


class RecommendationService:
    async def get_recommendations(
        self,
        session_id: str | None,
        country: str,
        vertical: str,
        product_offering: str,
        analysis_start_date: str | None = None,
        analysis_end_date: str | None = None,
    ) -> dict[str, Any]:
        try:
            logger.info("⚡ [Marketing AI - Energon] RecommendationService: %s | %s | %s", country, vertical, product_offering)

            data_agent = DataAgent(
                session_id=session_id,
                country=country,
                vertical=vertical,
                product_offering=product_offering,
                analysis_start_date=analysis_start_date,
                analysis_end_date=analysis_end_date,
            )
            result_content = await data_agent.get_content_insights_data()

            continue_recs = result_content.get("c_rec_df", pd.DataFrame())
            amplify_recs = result_content.get("a_rec_df", pd.DataFrame())
            boost_recs = result_content.get("b_rec_df", pd.DataFrame())

            all_recommendations = []
            rec_idx = 0

            if not continue_recs.empty:
                for _, row in continue_recs.iterrows():
                    rec = self._row_to_rec(row)
                    rec["id"] = f"rec_{rec_idx}"
                    rec_idx += 1
                    all_recommendations.append(rec)
            if not boost_recs.empty:
                for _, row in boost_recs.iterrows():
                    rec = self._row_to_rec(row)
                    rec["id"] = f"rec_{rec_idx}"
                    rec_idx += 1
                    all_recommendations.append(rec)

            all_recommendations.sort(key=lambda x: x.get("open_rate", 0.0), reverse=True)

            insights = {}
            try:
                amplify_content = result_content.get("a_content", pd.DataFrame())
                amplify_recs = result_content.get("a_rec_df", pd.DataFrame())
                continue_content = result_content.get("c_content", pd.DataFrame())
                continue_recs = result_content.get("c_rec_df", pd.DataFrame())
                deprioritise_content = result_content.get("d_content", pd.DataFrame())
                deprioritise_recs = result_content.get("d_rec_df", pd.DataFrame())
                boost_content = result_content.get("b_content", pd.DataFrame())
                boost_recs = result_content.get("b_rec_df", pd.DataFrame())

                if not amplify_recs.empty and not amplify_content.empty:
                    amplify_agent = AmplifyAgent(country=country, vertical=vertical, product_offering=product_offering)
                    ar = amplify_agent.generate_insights(amplify_recs, amplify_content)
                    insights["amplify"] = {"success_patterns": ar.get("insights", {}).get("success_patterns", [])}
                else:
                    insights["amplify"] = {"success_patterns": []}

                if not continue_recs.empty and not continue_content.empty:
                    continue_agent = ContinueAgent(country=country, vertical=vertical, product_offering=product_offering)
                    cr = continue_agent.generate_insights(continue_recs, continue_content)
                    insights["continue"] = {"success_patterns": cr.get("insights", {}).get("success_patterns", [])}
                else:
                    insights["continue"] = {"success_patterns": []}

                if not deprioritise_content.empty:
                    deprioritise_agent = DeprioritiseAgent(country=country, vertical=vertical, product_offering=product_offering)
                    dr = deprioritise_agent.generate_insights(deprioritise_recs, deprioritise_content)
                    insights["deprioritise"] = {"anti_patterns": dr.get("insights", {}).get("anti_patterns", [])}
                else:
                    insights["deprioritise"] = {"anti_patterns": []}

                if not boost_recs.empty or not boost_content.empty:
                    boost_agent = BoostAgent(country=country, vertical=vertical, product_offering=product_offering)
                    br = boost_agent.generate_insights(boost_recs, boost_content)
                    insights["boost"] = {"suggested_combinations": br.get("insights", {}).get("suggested_combinations", [])}
                else:
                    insights["boost"] = {"suggested_combinations": []}

            except Exception as e:
                logger.exception("⚡ [Marketing AI - Energon] Failed to generate insights: %s", e)
                insights = {
                    "amplify": {"success_patterns": []},
                    "continue": {"success_patterns": []},
                    "deprioritise": {"anti_patterns": []},
                    "boost": {"suggested_combinations": []},
                }

            return {
                "success": True,
                "recommendations": all_recommendations,
                "insights": insights,
            }

        except Exception as e:
            from fastapi import HTTPException

            if isinstance(e, HTTPException):
                raise  # Let 401/503 etc. propagate so frontend gets proper status
            logger.exception("⚡ [Marketing AI - Energon] Failed to fetch recommendations: %s", e)
            return {
                "success": False,
                "error": str(e),
                "recommendations": [],
                "insights": {
                    "amplify": {"success_patterns": []},
                    "continue": {"success_patterns": []},
                    "deprioritise": {"anti_patterns": []},
                    "boost": {"suggested_combinations": []},
                },
            }

    def _row_to_rec(self, row: pd.Series) -> dict:
        return {
            "value_proposition": str(row.get("value_proposition", "")),
            "primary_tone": str(row.get("primary_tone", "")),
            "promo_type": str(row.get("promo_type", "no_promo")),
            "user_segment_type": str(row.get("user_segment_type", "All Users")),
            "open_rate": float(row.get("open_rate", 0.0)) if pd.notna(row.get("open_rate")) else 0.0,
            "sent_count": int(row.get("sent_count", 0)) if pd.notna(row.get("sent_count")) else 0,
            "opened_count": int(row.get("opened_count", 0)) if pd.notna(row.get("opened_count")) else 0,
        }
