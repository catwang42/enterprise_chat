"""
LLM Model Router - Centralized provider management for multiple LLM providers.

This module provides a unified interface for managing LLM providers (OpenAI, Anthropic, Google, Azure)
with provider-specific handling for model compatibility and response normalization.
"""

from app.llm.router import ModelRouter

__all__ = ["ModelRouter"]

