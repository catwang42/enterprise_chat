"""
Base class for non-chat applications.

This module defines the structure for traditional web applications
that don't use LLM-based chat interfaces but can leverage agent creation.

For full agent support (MCP tools, LangGraph), non-chat apps should have
a YAML configuration file in app/apps/non_chat/configs/{app_name}.yaml.
Simple LLM usage (create_simple_llm) does not require YAML config.
"""

import logging
from typing import Any, Dict, List, Optional

from app.agents.config import AgentType
from app.apps.base import AppMetadata, BaseApp
from app.apps.loader import config_loader

logger = logging.getLogger(__name__)


class BaseNonChatApp(BaseApp):
    """
    Base class for non-chat based applications.

    Non-chat applications are traditional web apps with query-based
    analysis workflows. This class provides agent creation capabilities
    so non-chat apps can leverage the centralized agent system.

    For full agent support (MCP tools, LangGraph), apps must have a
    YAML configuration file. Simple LLM usage does not require config.
    """

    def __init__(self, metadata: AppMetadata):
        """
        Initialize a non-chat app.

        Automatically loads YAML configuration if available in
        app/apps/non_chat/configs/{app_name}.yaml.

        Args:
            metadata: Application metadata
        """
        super().__init__(metadata)

        # Load YAML config if available
        self._load_config()

    def _load_config(self) -> None:
        """Load YAML configuration for this app if available."""
        app_name = self.get_app_name()
        config = config_loader.load_non_chat_app_config(app_name)

        if config:
            self._base_config = config
            # Set default agent type from config if available
            agent_type = config.get_agent_type()
            if agent_type:
                self._default_agent_type = agent_type
                logger.info(
                    "Loaded YAML config for %s with agent type %s, prompt: %s",
                    app_name,
                    agent_type.name if hasattr(agent_type, 'name') else str(agent_type),
                    config.prompt_file or "None",
                )
        else:
            logger.debug(
                "No YAML config found for %s - using programmatic configuration",
                app_name,
            )

    def get_config(self):
        """
        Get the YAML configuration for this app if available.

        Returns:
            NonChatAppConfig if loaded, None otherwise
        """
        return self._base_config

    def has_config(self) -> bool:
        """
        Check if this app has a YAML configuration.

        Returns:
            True if YAML config is loaded, False otherwise
        """
        return self._base_config is not None

    def get_app_name(self) -> str:
        """Get the application name."""
        return self.metadata.app_name

    def get_app_type(self) -> str:
        """Get the app type."""
        return "non_chat"

    async def create_agent_factory(
        self,
        username: Optional[str] = None,
        agent_type: Optional[AgentType] = None,
        session_id: Optional[str] = None,
        enabled_mcps: Optional[list[str]] = None,
        mcp_ranking: Optional[list[dict]] = None,
        tool_selections: Optional[dict[str, list[str]]] = None,
        **kwargs,
    ) -> tuple[Any, Any]:
        """
        Create an agent factory for this non-chat app with YAML-based overrides.

        This method overrides the base implementation to allow non-chat apps
        to load LLM settings (model, temperature, etc.) directly from their
        YAML configuration, since they often don't have a chat-style sidebar.

        Args:
            username: Optional username
            agent_type: Optional agent type override
            session_id: Optional session ID
            enabled_mcps: Optional MCP servers override
            mcp_ranking: Optional MCP ranking override
            tool_selections: Optional tool selections override
            **kwargs: Additional overrides for agent settings

        Returns:
            Tuple of (agent_factory, client_manager)
        """
        from app.agents.adk_agent import create_agent_factory
        from app.agents.config import LLMProvider

        # 1. Determine agent type
        if agent_type is None:
            if self._base_config:
                agent_type = self._base_config.get_agent_type()
            agent_type = (
                agent_type or self._default_agent_type or AgentType.INSIGHTS_GENERATION
            )

        # 2. Extract settings from YAML (non-chat specific)
        settings = getattr(self._base_config, "agent_settings", {}) or {}

        # 3. Determine LLM Provider
        llm_provider_str = kwargs.get("llm_provider") or settings.get("llm_provider")
        try:
            llm_provider = (
                LLMProvider[llm_provider_str.upper()]
                if llm_provider_str
                else LLMProvider.ANTHROPIC
            )
        except (KeyError, AttributeError):
            llm_provider = LLMProvider.ANTHROPIC

        # 4. Prepare parameters: Request (kwargs) > YAML (settings) > Defaults
        params = {
            "username": username,
            "agent_type": agent_type,
            "session_id": session_id,
            "enabled_mcps": enabled_mcps
            or (self._base_config.mcp_servers if self._base_config else None),
            "mcp_ranking": mcp_ranking,
            "tool_selections": tool_selections,
            "llm_provider": llm_provider,
            "openai_model": kwargs.get("openai_model") or settings.get("openai_model"),
            "anthropic_model": kwargs.get("anthropic_model")
            or settings.get("anthropic_model"),
            "google_model": kwargs.get("google_model") or settings.get("google_model"),
            "azure_ai_model": kwargs.get("azure_ai_model")
            or settings.get("azure_ai_model"),
            "temperature": kwargs.get("temperature", settings.get("temperature", 0.0)),
            "max_tokens": kwargs.get("max_tokens", settings.get("max_tokens", 8000)),
            "timeout": kwargs.get("timeout", settings.get("timeout", 600)),
            "enable_extended_thinking": kwargs.get(
                "enable_extended_thinking", settings.get("enable_extended_thinking", False)
            ),
            "thinking_budget_tokens": kwargs.get(
                "thinking_budget_tokens", settings.get("thinking_budget_tokens")
            ),
            "app_type": self.get_app_type(),
        }

        logger.info(
            "Creating non-chat agent factory for %s using %s provider",
            self.get_app_name(),
            llm_provider.name,
        )

        return await create_agent_factory(**params)
