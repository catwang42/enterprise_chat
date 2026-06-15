"""
Non-chat application registry.

This module provides a registry for non-chat applications.
"""

import logging
from typing import Dict, List, Optional

from app.apps.base import BaseAppRegistry
from app.apps.loader import config_loader
from app.apps.non_chat.base import AppMetadata

logger = logging.getLogger(__name__)


class NonChatAppRegistry(BaseAppRegistry):
    """
    Registry for non-chat applications.

    This singleton class manages all non-chat applications, loading them from
    YAML configurations and providing lookup methods by app name or enum.
    """

    def __init__(self):
        """Initialize the registry and load all non-chat apps."""
        super().__init__(app_type="non_chat")
        self._load_apps()

    def _load_apps(self):
        """Load all non-chat apps from YAML configurations."""
        configs = config_loader.load_all_non_chat_configs()

        from app.apps.non_chat.base import BaseNonChatApp

        for app_name, config in configs.items():
            # Create app instance from config
            app = BaseNonChatApp(
                metadata=config.metadata or AppMetadata(app_name=config.app_name)
            )
            self.register_app(app_name, app)

        logger.info(f"Total non-chat apps registered: {len(self._apps)}")

    def reload_apps(self):
        """Reload all apps from configurations."""
        self._apps.clear()
        self._enum_map.clear()
        self._load_apps()


# Global registry instance
non_chat_app_registry = NonChatAppRegistry()
