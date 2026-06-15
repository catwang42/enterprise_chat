"""
Data types for summarization flow.

Defines dataclasses used across the summarization subsystem.
"""

from dataclasses import dataclass
from typing import Any


@dataclass
class SummarizationResult:
    """
    Result of summarization operation.

    Contains metrics and data for both AUTO and MANUAL triggers.
    Uses 'occurred' field for backward compatibility with existing code.
    """
    # Common fields (backward compatible with old SummarizationResult)
    occurred: bool  # Changed from 'success' for backward compatibility
    reason: str | None = None  # Error reason if occurred=False
    summary_message: str | None = None
    messages_before: int = 0
    messages_after: int = 0
    tokens_before: int = 0
    tokens_after: int = 0
    new_thread_id: str | None = None
    new_config: dict | None = None
    summarized_messages: list | None = None

    # Auto-specific fields
    events_for_streaming: list[dict] | None = None  # Start/result events for streaming

    # Convenience properties
    @property
    def success(self) -> bool:
        """Alias for 'occurred' for more semantic clarity in new code."""
        return self.occurred

    @property
    def compression_ratio(self) -> float | None:
        """Calculate compression ratio (tokens_before / tokens_after)."""
        if self.tokens_after > 0:
            return self.tokens_before / self.tokens_after
        return None

    @property
    def model_used(self) -> str | None:
        """Model name used for summarization (derived from metadata if needed)."""
        # Could be populated from agent config if needed
        return None


@dataclass
class SummarizationCheck:
    """
    Result of threshold check.

    Used by ThresholdChecker to determine if summarization should trigger.
    """
    should_trigger: bool
    messages_count: int
    tokens_before: int
    context_status: Any  # ContextStatus from ContextManager


@dataclass
class AgentConfiguration:
    """
    Complete agent configuration for summarization.

    Used by ConfigResolver when resolving agent settings from database.
    """
    agent_name: str
    model_name: str
    llm_provider: Any  # LLMProvider enum
    openai_model: str | None
    anthropic_model: str | None
    google_model: str | None
    azure_ai_model: str | None
    system_prompt: str | None
