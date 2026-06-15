import logging
from typing import Any

from app.apps.non_chat.comms_compass.config import ContentGeneratorConfig
from app.apps.non_chat.comms_compass.content_generation.generator import (
    generate_content_variants,
)

logger = logging.getLogger(__name__)


class CommsCompassProcessor:
    async def generate_content(
        self,
        country: str,
        vertical: str,
        product_offering: str,
        additional_context: str,
        campaign_objective: str | None = None,
        value_proposition: str | None = None,
        primary_tone: str | None = None,
        user_segment_type: str = "All Users",
        num_variants: int = ContentGeneratorConfig.NUM_VARIANTS,
        contains_promo: bool = False,
        promo_type: str = "",
        promo_mechanics: str | None = None,
        insights: dict | None = None,
        label_definitions: dict[str, dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        import asyncio

        recommendation = {
            "value_proposition": value_proposition or "Convenience",
            "primary_tone": primary_tone or "Friendly",
            "user_segment_type": user_segment_type,
            "promo_type": promo_type if contains_promo else "no_promo",
        }

        logger.info(
            "⚡ [Marketing AI - Energon] generating content: country=%s vertical=%s product=%s num_variants=%d",
            country,
            vertical,
            product_offering,
            num_variants,
        )

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: generate_content_variants(
                country=country,
                vertical=vertical,
                product_offering=product_offering,
                recommendation=recommendation,
                num_variants=num_variants,
                campaign_objective=campaign_objective,
                additional_context=additional_context,
                promo_mechanics=promo_mechanics,
                insights=insights,
                label_definitions=label_definitions,
            ),
        )

        if result.get("success"):
            logger.info("⚡ [Marketing AI - Energon] Generated %d variants", len(result.get("variants", [])))
        else:
            logger.warning("⚡ [Marketing AI - Energon] Content generation failed: %s", result.get("error"))

        return result

    async def cleanup(self):
        pass
