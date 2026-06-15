"""
Chat-based applications package.

This package contains all chat-based applications with LLM agent integration.
Each app is configured via YAML files in the configs/ directory.
"""

from app.apps.chat.base import (
    BaseChatApp,
    ChatAppConfig,
    ChatAppFeatures,
    ChatAppSecurity,
    ChatAppAccessControl,
)
from app.apps.chat.registry import ChatAppRegistry, chat_app_registry

__all__ = [
    "BaseChatApp",
    "ChatAppConfig",
    "ChatAppFeatures",
    "ChatAppSecurity",
    "ChatAppAccessControl",
    "ChatAppRegistry",
    "chat_app_registry",
]
