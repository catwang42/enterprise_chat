"""
Unified Portal Registry.

This module provides a single entry point for all applications (chat and non-chat)
in the Analytics Portal.
"""

import logging
from typing import Dict, List, Optional, Union

from app.apps.base import BaseApp
from app.apps.chat.registry import chat_app_registry
from app.apps.non_chat.registry import non_chat_app_registry

logger = logging.getLogger(__name__)


class PortalRegistry:
    """
    Unified registry for all portal applications.

    This class coordinates lookups across both chat and non-chat registries,
    providing a single API for application management.
    """

    def get_app(self, name: str) -> Optional[BaseApp]:
        """
        Get application by name from any registry.

        Args:
            name: The application or agent name

        Returns:
            BaseApp instance if found, None otherwise
        """
        # Try chat registry first (most common)
        app = chat_app_registry.get_app(name)
        if app:
            return app

        # Fallback to non-chat registry
        return non_chat_app_registry.get_app(name)

    def get_app_by_enum(self, enum_name: str) -> Optional[BaseApp]:
        """
        Get application by AgentType enum name from any registry.

        Args:
            enum_name: The enum name (e.g., 'INSIGHTS_GENERATION')

        Returns:
            BaseApp instance if found, None otherwise
        """
        # Try chat registry first
        app = chat_app_registry.get_app_by_enum(enum_name)
        if app:
            return app

        # Fallback to non-chat registry
        return non_chat_app_registry.get_app_by_enum(enum_name)

    def get_chat_apps(self) -> Dict[str, BaseApp]:
        """
        Get all chat apps.

        Returns:
            Dictionary mapping agent names to BaseApp objects
        """
        return chat_app_registry.get_all_apps()

    def get_non_chat_apps(self) -> Dict[str, BaseApp]:
        """
        Get all non-chat apps.

        Returns:
            Dictionary mapping agent names to BaseApp objects
        """
        return non_chat_app_registry.get_all_apps()

    def get_all_apps(self) -> Dict[str, BaseApp]:
        """
        Get all registered applications across all types.

        Returns:
            Dictionary mapping names to BaseApp objects
        """
        all_apps = chat_app_registry.get_all_apps()
        all_apps.update(non_chat_app_registry.get_all_apps())
        return all_apps

    def get_all_app_names(self) -> List[str]:
        """
        Get a list of all application names.

        Returns:
            List of application names
        """
        names = chat_app_registry.get_all_app_names()
        names.extend(non_chat_app_registry.get_all_app_names())
        return names

    def reload_all(self):
        """Reload all registries from disk."""
        chat_app_registry.reload_apps()
        non_chat_app_registry.reload_apps()
        logger.info("All portal registries reloaded")


# Global portal registry instance
portal_registry = PortalRegistry()
