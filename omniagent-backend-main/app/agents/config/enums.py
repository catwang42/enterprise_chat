"""
LLM Provider and Model Enums.

This module contains enum definitions for LLM providers and models,
extracted from tile_config.py for better separation of concerns.
"""

from enum import Enum


class LLMProvider(str, Enum):
    """Supported LLM providers for the agent."""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    AZURE_AI = "azure_ai"

    def __str__(self) -> str:
        return str(self.value)


class EnterpriseGPTAnthropicModel(str, Enum):
    """
    Anthropic models available through EnterpriseGPT.

    Refer to full list of models here:
    https://public-api.enterprisegpt.managed.catwalk-k8s.stg-example.com/models
    """

    CLAUDE_3_OPUS = "anthropic.claude-3-opus-20240229-v1:0"
    CLAUDE_3_HAIKU = "anthropic.claude-3-haiku-20240307-v1:0"
    CLAUDE_3_SONNET = "anthropic.claude-3-sonnet-20240229-v1:0"
    CLAUDE_35_SONNET = "anthropic.claude-3-5-sonnet-20240620-v1:0"
    CLAUDE_37_SONNET = "us.anthropic.claude-3-7-sonnet-20250219-v1:0"
    CLAUDE_4_SONNET = "us.anthropic.claude-sonnet-4-20250514-v1:0"
    CLAUDE_45_SONNET = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
    CLAUDE_46_SONNET = "global.anthropic.claude-sonnet-4-6"

    def __str__(self) -> str:
        return str(self.value)
