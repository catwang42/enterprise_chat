"""
Chat application registry.

This module provides a centralized registry for all chat-based applications,
loading them from YAML configurations at startup.
"""

import logging
from typing import Dict, List, Optional

from app.apps.base import BaseAppRegistry
from app.apps.loader import config_loader

logger = logging.getLogger(__name__)


class ChatAppRegistry(BaseAppRegistry):
    """
    Registry for all chat-based applications.

    This singleton class manages all chat applications, loading them from
    YAML configurations and providing lookup methods by agent name or enum.
    """

    def __init__(self):
        """Initialize the registry and load all chat apps."""
        super().__init__(app_type="chat")
        self._load_apps()

    def _load_apps(self):
        """Load all chat apps from YAML configurations."""
        configs = config_loader.load_all_chat_configs()

        from app.apps.chat.base import BaseChatApp

        for agent_name, config in configs.items():
            app = BaseChatApp(config)
            self.register_app(agent_name, app)

        logger.info(f"Total chat apps registered: {len(self._apps)}")

    def reload_apps(self):
        """Reload all apps from configurations."""
        self._apps.clear()
        self._enum_map.clear()
        config_loader.reload_configs()
        self._load_apps()


# Global registry instance
# Note: This will be initialized after YAML configs are created
# For now, it will have 0 apps until configs are added
chat_app_registry = ChatAppRegistry()
