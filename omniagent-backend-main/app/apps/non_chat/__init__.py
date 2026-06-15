"""
Non-chat applications package.

This package contains traditional web applications that don't use
LLM-based chat interfaces (e.g., Funnelytics).
"""

from app.apps.non_chat.base import BaseNonChatApp

__all__ = ["BaseNonChatApp"]
