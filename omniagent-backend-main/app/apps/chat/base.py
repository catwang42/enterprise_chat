"""
Base classes for chat-based applications.

This module defines the structure and behavior of chat-based applications
that use LLM agents configured via YAML files.
"""

from typing import Set

from app.apps.base import (
    AppAccessControl,
    AppFeatures,
    AppMetadata,
    AppSecurity,
    BaseApp,
    UnifiedAppConfig,
)


# Aliases for backward compatibility
ChatAppFeatures = AppFeatures
ChatAppSecurity = AppSecurity
ChatAppAccessControl = AppAccessControl


class ChatAppConfig(UnifiedAppConfig):
    """
    Configuration model for chat applications loaded from YAML.

    Maintains backward compatibility with chat-specific naming while
    inheriting from the unified configuration model.
    """

    pass


class BaseChatApp(BaseApp):
    """
    Base class for chat-based applications.

    This class provides the implementation for all chat apps configured
    via YAML files. It maintains backward compatibility with the old
    AgentType enum interface.
    """

    def __init__(self, config: ChatAppConfig):
        """
        Initialize a chat app from configuration.

        Args:
            config: ChatAppConfig loaded from YAML
        """
        super().__init__(config.metadata or AppMetadata(app_name=config.app_name))
        self.config = config
        self._base_config = config

    def get_app_name(self) -> str:
        """Get the application name."""
        return self.config.app_name

    def get_display_name(self) -> str:
        """Get the display name (same as app_name for chat apps)."""
        return self.config.app_name

    def get_app_type(self) -> str:
        """Get the app type."""
        return "chat"

