"""Shared default provider/model helpers.

Keeps model defaults aligned across chat runtime, selection APIs, and eval flows.
"""

from app.agents.config import EnterpriseGPTAnthropicModel, LLMProvider
from app.utils.constants import DEFAULT_AZURE_AI_MODEL, DEFAULT_GOOGLE_MODEL, DEFAULT_OPENAI_MODEL

DEFAULT_LLM_PROVIDER = LLMProvider.ANTHROPIC.value


def get_default_model_for_provider(provider: str) -> str:
    """Return the runtime default model for a given provider."""
    normalized = str(provider or DEFAULT_LLM_PROVIDER).strip().lower()

    if normalized == LLMProvider.OPENAI.value:
        return DEFAULT_OPENAI_MODEL
    if normalized == LLMProvider.GOOGLE.value:
        return DEFAULT_GOOGLE_MODEL
    if normalized == LLMProvider.AZURE_AI.value:
        return DEFAULT_AZURE_AI_MODEL

    # Keep eval/default selection aligned with the unlocked brick UI default.
    return EnterpriseGPTAnthropicModel.CLAUDE_45_SONNET.value
