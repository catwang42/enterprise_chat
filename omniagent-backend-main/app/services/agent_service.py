"""
Agent lookup service - replaces AgentType enum.

This module provides string-based agent lookups using the portal registry,
enabling dynamic agent creation without code deployments.

Part of Phase 3: Remove AgentType Enum.
"""

import logging

logger = logging.getLogger(__name__)


class AgentService:
    """
    Service for agent lookups - replacement for AgentType enum.

    All methods use string-based lookups via portal_registry,
    allowing agents to be added via database without code changes.
    """

    @staticmethod
    def exists(agent_name: str) -> bool:
        """
        Check if an agent exists in the registry.

        Args:
            agent_name: The agent identifier (e.g., 'insights_generation')

        Returns:
            True if agent exists, False otherwise
        """
        from app.apps.registry import portal_registry
        return portal_registry.get_app(agent_name) is not None

    @staticmethod
    def get_app(agent_name: str):
        """
        Get the app instance for an agent.

        Args:
            agent_name: The agent identifier

        Returns:
            BaseApp instance if found, None otherwise
        """
        from app.apps.registry import portal_registry
        return portal_registry.get_app(agent_name)

    @staticmethod
    def get_app_name(agent_name: str) -> str | None:
        """
        Get the display name for an agent.

        Args:
            agent_name: The agent identifier

        Returns:
            Display name string or None if not found
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.get_app_name() if app else None

    @staticmethod
    def get_all_agent_names() -> list[str]:
        """
        Get all registered agent names.

        Returns:
            List of all agent name identifiers
        """
        from app.apps.registry import portal_registry
        return portal_registry.get_all_app_names()

    @staticmethod
    def get_chat_apps() -> dict:
        """
        Get all chat apps.

        Returns:
            Dictionary mapping agent names to BaseApp objects
        """
        from app.apps.registry import portal_registry   
        return portal_registry.get_chat_apps()

    @staticmethod
    def get_non_chat_apps() -> dict:
        """
        Get all non-chat apps.

        Returns:
            Dictionary mapping agent names to BaseApp objects
        """
        from app.apps.registry import portal_registry
        return portal_registry.get_non_chat_apps()

    @staticmethod
    def get_all_apps() -> dict:
        """
        Get all registered apps.

        Returns:
            Dictionary mapping names to BaseApp objects
        """
        from app.apps.registry import portal_registry
        return portal_registry.get_all_apps()

    @staticmethod
    def get_enabled_mcp_servers(agent_name: str) -> set[str]:
        """
        Get enabled MCP servers for an agent.

        Args:
            agent_name: The agent identifier

        Returns:
            Set of MCP server names enabled for this agent
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.get_enabled_mcp_servers() if app else set()

    @staticmethod
    def is_editable(agent_name: str) -> bool:
        """
        Check if an agent's system prompt is editable.

        Args:
            agent_name: The agent identifier

        Returns:
            True if system prompt can be edited, False otherwise
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.is_editable() if app else True

    @staticmethod
    def is_user_specific(agent_name: str) -> bool:
        """
        Check if an agent is user-specific (each user has their own data).

        Args:
            agent_name: The agent identifier

        Returns:
            True if user-specific, False if global
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.is_user_specific() if app else False

    @staticmethod
    def is_hidden(agent_name: str) -> bool:
        """
        Check if an agent is hidden from regular users.

        Args:
            agent_name: The agent identifier

        Returns:
            True if hidden, False otherwise
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.is_hidden() if app else False

    @staticmethod
    def is_restricted(agent_name: str) -> bool:
        """
        Check if an agent has restricted access (blocked at API level).

        Restricted agents cannot be accessed even with direct URLs.
        Users without permission will get 403 errors when trying to chat.

        Args:
            agent_name: The agent identifier

        Returns:
            True if restricted, False otherwise
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.is_restricted() if app else False

    @staticmethod
    def is_model_selection_open(agent_name: str) -> bool:
        """
        Check if model selection is open to all users for an agent.

        Args:
            agent_name: The agent identifier

        Returns:
            True if model selection open to all, False if role-restricted
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.is_model_selection_open() if app else False

    @staticmethod
    def get_prompt_filename(agent_name: str) -> str | None:
        """
        Get the prompt filename for an agent.

        Args:
            agent_name: The agent identifier

        Returns:
            Markdown filename for agent's instruction prompt, or None
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.get_prompt_filename() if app else None

    @staticmethod
    def get_display_name(agent_name: str) -> str | None:
        """
        Get the display name for an agent (alias for get_app_name).

        Args:
            agent_name: The agent identifier

        Returns:
            Human-readable display name or None
        """
        return AgentService.get_app_name(agent_name)

    @staticmethod
    def get_agent_name_by_app_name(app_name: str) -> str | None:
        """
        Get the agent identifier from a display name.

        Args:
            app_name: The display name (e.g., "Insights Lab")

        Returns:
            Agent identifier (e.g., "insights_generation") or None if not found
        """
        from app.apps.registry import portal_registry
        for app in portal_registry.get_all_apps().values():
            if app.get_app_name() == app_name:
                return app.get_agent_name()
        return None

    @staticmethod
    def should_redact_messages(agent_name: str) -> bool:
        """
        Check if messages should be redacted for an agent.

        Args:
            agent_name: The agent identifier

        Returns:
            True if messages should be redacted, False otherwise
        """
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        return app.should_redact_messages() if app else False


# Singleton instance for convenience
agent_service = AgentService()
