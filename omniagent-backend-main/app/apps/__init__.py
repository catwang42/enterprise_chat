"""
Apps package for Analytics Portal.

This package contains all application definitions organized by type:
- chat: Chat-based applications with LLM agents (YAML-configured)
- non_chat: Traditional web applications
"""

from app.apps.base import AppMetadata, BaseApp

__all__ = ["AppMetadata", "BaseApp"]
