"""
Evals options provider for the custom evals runner UI.

Provides dynamic options for:
- Available bricks/tiles for evaluation
- Available evaluation datasets from EvalsHub
"""

import logging
from typing import Any

from app.agents.config.permissions import can_view_agent
from app.services.agent_service import agent_service
from app.services.evalshub_service import EvalsHubService

logger = logging.getLogger(__name__)


class EvalsOptionsProvider:
    """Provides dynamic options for evals runner form fields."""

    @classmethod
    async def get_options(
        cls,
        field: str,
        runnable_config: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Return options for a specific field."""
        if field == "target_brick":
            return await cls.get_available_bricks(runnable_config=runnable_config)
        if field == "dataset_name":
            return await cls.get_datasets()
        raise ValueError(f"Unsupported field: {field}")

    @classmethod
    async def get_available_bricks(
        cls,
        runnable_config: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Return bricks available to the current deployment."""
        try:
            options: list[dict[str, Any]] = []
            username, groups = cls._extract_user_context(runnable_config)

            for agent_name, app in agent_service.get_all_apps().items():
                try:
                    if username and not can_view_agent(username, groups, agent_name):
                        continue

                    display_name = app.get_app_name() or agent_name
                    options.append(
                        {
                            "value": agent_name,
                            "label": display_name,
                            "description": f"Evaluate the {display_name} brick",
                        }
                    )
                except (AttributeError, ValueError) as exc:
                    logger.debug("Skipping agent %s: %s", agent_name, exc)

            options.sort(key=lambda x: x["label"].lower())
            logger.info(
                "Evals options: Found %d available bricks for user=%s",
                len(options),
                username or "unknown",
            )
            return options
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error fetching available bricks: %s", exc)
            return []

    @staticmethod
    def _extract_user_context(
        runnable_config: dict[str, Any] | None,
    ) -> tuple[str | None, list[str]]:
        """Read username/groups from the standard RunnableConfig payload."""
        configurable = {}
        if isinstance(runnable_config, dict):
            configurable = runnable_config.get("configurable", {}) or {}

        username = configurable.get("username")
        groups = configurable.get("groups") or []

        if not isinstance(groups, list):
            groups = list(groups) if groups else []

        return username, [str(group) for group in groups]

    @classmethod
    async def get_datasets(cls) -> list[dict[str, Any]]:
        """Return available EvalsHub datasets."""
        try:
            client = EvalsHubService.get_async_client()
            datasets = await client.list_datasets()

            options: list[dict[str, Any]] = []
            for ds in datasets:
                name = getattr(ds, "name", None)
                description = getattr(ds, "description", None)

                if name:
                    options.append(
                        {
                            "value": name,
                            "label": name,
                            "description": description or f"Dataset: {name}",
                        }
                    )

            options.sort(key=lambda x: x["label"].lower())
            logger.info("Evals options: Found %d datasets", len(options))
            return options
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error fetching datasets: %s", exc)
            return []
