"""
Backward-compatible AgentType enum.

This module provides a backward-compatible AgentType enum that bridges
to the new YAML-based configuration system. It maintains API compatibility
while using the ChatAppRegistry underneath.

DEPRECATION NOTICE:
The AgentType enum is deprecated and will be removed in a future release.
Use agent_service from app.services.agent_service instead:
  - agent_service.exists(agent_name) instead of AgentType.from_agent_name()
  - agent_service.get_all_apps() instead of iterating over AgentType
  - agent_service.is_user_specific(agent_name) instead of agent_type.is_user_specific()
"""

import warnings
from enum import Enum


class AgentType(Enum):
    """
    Backward-compatible AgentType enum.

    DEPRECATED: This enum is deprecated and will be removed in Phase 4.
    Use agent_service from app.services.agent_service instead:
      - agent_service.exists(agent_name) for validation
      - agent_service.get_all_apps() for iteration
      - agent_service.is_user_specific(agent_name) for flags
      - agent_service.get_app_name(agent_name) for display names

    Each enum value maps to a YAML-configured chat app.
    All methods delegate to the underlying BaseChatApp instance.

    This maintains 100% API compatibility with the old tile_config.py
    while using the new YAML-based configuration system.
    """

    # Keep all existing enum values for API compatibility
    INSIGHTS_GENERATION = "Insights Lab"
    INSIGHTS_DATA_AGENT = "Insights powered by Data Agent"
    MARKETMUSE = "MarketMuse"
    GEO_POI = "Geo POI"
    FINSIGHT = "Finsight"
    COUNTRY_INSIGHTS = "Country Insights"
    MEDALLION_ARCHITECTURE = "Medallion Architecture"
    INSTRUMENTATION_VALIDATOR = "Instrumentation Validator"
    STATSIG = "StatSig"
    DATA_QUALITY_GENERATOR = "Data Quality Generator"
    CONTEXTIQ = "ContextIQ"
    CORTANA = "Cortana"
    CORTANA_TEST = "Cortana Test"
    MI6 = "MI6"
    FINDATA_CHIMP = "FinData Chimp"
    JARVIS = "Jarvis"
    JARVIS_THAILAND = "Jarvis Thailand"
    TOP40_SCORECARD = "Top40 Impact Score Card"
    CONTRACTLAB = "ProcureLab"
    GFB_BI_HUB = "GFB BI Hub"
    CX_SELF_SERVE = "CX Self Serve"
    EXPEDITE = "Expedite"
    ACE_INSIGHTS_LAB = "ACE Insights Lab"
    CAMPAIGN_PULSE = "CampaignPulse"
    LENDING_INSIGHTS_LAB = "Lending Insights Lab"
    MONTE = "Monte"
    PAYMENT_INSIGHTS_LAB = "Payment Insights Lab"
    SPARTAN = "SPARTAN"

    def _get_app(self):
        """
        Get the underlying app from the unified portal registry.

        Returns:
            BaseApp instance or None if not found
        """
        # Lazy import to avoid circular dependency
        from app.apps.registry import portal_registry

        return portal_registry.get_app_by_enum(self.name)

    def get_app_name(self) -> str:
        """
        Get the app name for this agent type.

        Returns:
            The app name string used for session filtering and UI display.
        """
        return self.value

    def get_prompt_filename(self) -> str:
        """
        Get the prompt filename for this agent type.

        Returns:
            The markdown filename containing the agent's instruction prompt.
        """
        app = self._get_app()
        if app:
            return app.get_prompt_filename()
        raise ValueError(f"No app configuration found for {self.name}")

    def get_agent_name(self) -> str:
        """
        Get the agent name identifier for this agent type.

        Returns:
            The agent name used for routing and system identification.
        """
        app = self._get_app()
        if app:
            return app.get_agent_name()
        raise ValueError(f"No app configuration found for {self.name}")

    def get_display_name(self) -> str:
        """
        Get the display name for this agent type.

        Returns:
            The human-readable display name for UIs.
        """
        return self.value

    def get_enabled_mcp_servers(self) -> set[str]:
        """
        Get the set of MCP server names that should be enabled for this agent type.

        Returns:
            Set of MCP server names to enable for this agent type.
        """
        # Delegate to permissions module to handle MCP server logic
        from app.agents.config.permissions import get_enabled_mcp_servers_for_agent_type

        return get_enabled_mcp_servers_for_agent_type(self)

    def is_editable(self) -> bool:
        """
        Check if this agent type's system prompt is editable.

        Returns:
            True if the system prompt can be edited, False otherwise.
        """
        app = self._get_app()
        return app.is_editable() if app else True

    def is_user_specific(self) -> bool:
        """
        Check if this agent is user-specific (each user has their own data).

        Returns:
            True if the agent is user-specific, False if it's global.
        """
        app = self._get_app()
        return app.is_user_specific() if app else False

    def is_model_selection_open(self) -> bool:
        """
        Check if model selection is open to all users for this agent type.

        Returns:
            True if model selection is open to all users, False if restricted by roles.
        """
        app = self._get_app()
        return app.is_model_selection_open() if app else False

    def is_hidden(self) -> bool:
        """
        Check if this agent type is hidden from regular users in system prompts.

        Returns:
            True if the agent is hidden, False otherwise.
        """
        app = self._get_app()
        return app.is_hidden() if app else False

    def is_restricted(self) -> bool:
        """
        Check if this agent type has restricted access (blocked at API level).

        Restricted agents cannot be accessed even with direct URLs.
        Users without permission will get 403 errors when trying to chat.

        Returns:
            True if the agent is restricted (access control enforced), False otherwise.
        """
        app = self._get_app()
        return app.is_restricted() if app else False

    @classmethod
    def from_app_name(cls, app_name: str) -> "AgentType":
        """
        Get the AgentType from an app name.

        DEPRECATED: Use agent_service.get_agent_name_by_app_name() instead.

        Args:
            app_name: The app name to look up

        Returns:
            The corresponding AgentType

        Raises:
            ValueError: If the app name is not found
        """
        warnings.warn(
            "AgentType.from_app_name() is deprecated. "
            "Use agent_service.get_agent_name_by_app_name() instead.",
            DeprecationWarning,
            stacklevel=2
        )
        for agent_type in cls:
            if agent_type.value == app_name:
                return agent_type
        raise ValueError(f"Unknown app name: {app_name}")

    @classmethod
    def from_agent_name(cls, agent_name: str) -> "AgentType":
        """
        Get the AgentType from an agent name.

        DEPRECATED: Use agent_service.exists() for validation instead.

        Args:
            agent_name: The agent name to look up

        Returns:
            The corresponding AgentType

        Raises:
            ValueError: If the agent name is not found
        """
        warnings.warn(
            "AgentType.from_agent_name() is deprecated. "
            "Use agent_service.exists(agent_name) for validation instead.",
            DeprecationWarning,
            stacklevel=2
        )
        # Lazy import to avoid circular dependency
        from app.apps.chat.registry import chat_app_registry

        app = chat_app_registry.get_app(agent_name)
        if app:
            # Find matching enum by enum name
            enum_name = app.config.agent_type_enum
            try:
                return cls[enum_name]
            except KeyError:
                pass
        raise ValueError(f"Unknown agent name: {agent_name}")

    @classmethod
    def get_app_name_for_type(cls, agent_type: "AgentType") -> str:
        """
        Get the app name for a given agent type.

        Args:
            agent_type: The agent type to get the app name for

        Returns:
            The app name string used for session filtering and UI display.
        """
        return agent_type.value
