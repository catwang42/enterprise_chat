"""
Context Management Utilities

Helper utilities for managing conversation context including:
- Checking if context is approaching limits
- Determining when summarization is needed
- Tracking summarization events
"""

import logging
from typing import Optional

from app.storage.conversation_service import ConversationService
from app.agents.config.context_limits import CONTEXT_LIMITS

logger = logging.getLogger(__name__)

# Default thresholds for automatic actions
DEFAULT_WARNING_THRESHOLD = 0.80  # 80% - warn user
DEFAULT_SUMMARIZATION_THRESHOLD = 0.85  # 85% - trigger auto-summarization
DEFAULT_CRITICAL_THRESHOLD = 0.95  # 95% - critical, may fail


class ContextStatus:
    """Status of conversation context usage."""

    def __init__(
        self,
        session_id: str,
        total_tokens: int,
        context_limit: int,
        usage_percentage: float,
        should_warn: bool,
        should_summarize: bool,
        is_critical: bool,
        summarization_count: int
    ):
        self.session_id = session_id
        self.total_tokens = total_tokens
        self.context_limit = context_limit
        self.usage_percentage = usage_percentage
        self.should_warn = should_warn
        self.should_summarize = should_summarize
        self.is_critical = is_critical
        self.summarization_count = summarization_count

    def __repr__(self):
        return (
            f"ContextStatus(session={self.session_id}, "
            f"tokens={self.total_tokens}/{self.context_limit}, "
            f"usage={self.usage_percentage:.1f}%, "
            f"summarized={self.summarization_count}x)"
        )


class ContextManager:
    """Manages conversation context limits and summarization."""

    def __init__(
        self,
        warning_threshold: float = DEFAULT_WARNING_THRESHOLD,
        summarization_threshold: float = DEFAULT_SUMMARIZATION_THRESHOLD,
        critical_threshold: float = DEFAULT_CRITICAL_THRESHOLD
    ):
        """
        Initialize context manager.

        Args:
            warning_threshold: Percentage (0-1) to warn user
            summarization_threshold: Percentage (0-1) to trigger summarization
            critical_threshold: Percentage (0-1) to consider critical
        """
        self.warning_threshold = warning_threshold
        self.summarization_threshold = summarization_threshold
        self.critical_threshold = critical_threshold

    @staticmethod
    def get_model_context_limit(model_name: str) -> int:
        """
        Get context limit for a model.

        Args:
            model_name: Name of the model

        Returns:
            Context limit in tokens (uses context_limits.py as source of truth)
        """
        from app.agents.config.context_limits import get_context_limits
        limits = get_context_limits(model_name)
        return limits["total_limit"]

    def check_context_status(
        self,
        session_id: str,
        model_name: str,
        system_prompt: Optional[str] = None,
        tools: Optional[list] = None
    ) -> ContextStatus:
        """
        Check the context status for a conversation.

        Args:
            session_id: Session to check
            model_name: Model being used
            system_prompt: System prompt (for accurate token counting)
            tools: Tool definitions (for accurate token counting)

        Returns:
            ContextStatus object with current state
        """
        # Calculate total context tokens
        total_tokens = ConversationService.calculate_total_context_tokens(
            session_id=session_id,
            model_name=model_name,
            system_prompt=system_prompt,
            tools=tools
        )

        # Get context limit for model
        context_limit = self.get_model_context_limit(model_name)

        # Calculate usage percentage
        usage_percentage = (total_tokens / context_limit) * 100
        usage_ratio = total_tokens / context_limit

        # Determine action flags
        should_warn = usage_ratio >= self.warning_threshold
        should_summarize = usage_ratio >= self.summarization_threshold
        is_critical = usage_ratio >= self.critical_threshold

        # Get current summarization count
        summarization_count = ConversationService.get_summarization_count(session_id)

        return ContextStatus(
            session_id=session_id,
            total_tokens=total_tokens,
            context_limit=context_limit,
            usage_percentage=usage_percentage,
            should_warn=should_warn,
            should_summarize=should_summarize,
            is_critical=is_critical,
            summarization_count=summarization_count
        )

    def should_trigger_summarization(
        self,
        session_id: str,
        model_name: str,
        system_prompt: Optional[str] = None,
        tools: Optional[list] = None,
        max_summarizations: Optional[int] = None
    ) -> tuple[bool, ContextStatus]:
        """
        Check if summarization should be triggered.

        Args:
            session_id: Session to check
            model_name: Model being used
            system_prompt: System prompt (optional)
            tools: Tool definitions (optional)
            max_summarizations: Maximum times to summarize (None = unlimited)

        Returns:
            Tuple of (should_summarize: bool, status: ContextStatus)
        """
        status = self.check_context_status(session_id, model_name, system_prompt, tools)

        # Don't summarize if already at max
        if max_summarizations is not None and status.summarization_count >= max_summarizations:
            logger.warning(
                f"Session {session_id} at max summarizations "
                f"({status.summarization_count}/{max_summarizations})"
            )
            return False, status

        return status.should_summarize, status

    def record_summarization(self, session_id: str) -> int:
        """
        Record that a summarization occurred.

        Args:
            session_id: Session that was summarized

        Returns:
            New summarization count
        """
        count = ConversationService.increment_summarization_count(session_id)
        logger.info(f"Recorded summarization for session {session_id} (count: {count})")
        return count


# Convenience functions for quick checks

def check_if_should_summarize(
    session_id: str,
    model_name: str,
    system_prompt: Optional[str] = None,
    tools: Optional[list] = None,
    threshold: float = DEFAULT_SUMMARIZATION_THRESHOLD
) -> bool:
    """
    Quick check if session should be summarized.

    Args:
        session_id: Session to check
        model_name: Model being used
        system_prompt: System prompt (optional)
        tools: Tool definitions (optional)
        threshold: Custom threshold (default 0.85 = 85%)

    Returns:
        True if should summarize, False otherwise
    """
    manager = ContextManager(summarization_threshold=threshold)
    should_summarize, _ = manager.should_trigger_summarization(
        session_id, model_name, system_prompt, tools
    )
    return should_summarize


def get_context_usage_percentage(
    session_id: str,
    model_name: str,
    system_prompt: Optional[str] = None,
    tools: Optional[list] = None
) -> float:
    """
    Get context usage as a percentage (0-100).

    Args:
        session_id: Session to check
        model_name: Model being used
        system_prompt: System prompt (optional)
        tools: Tool definitions (optional)

    Returns:
        Usage percentage (e.g., 82.5 for 82.5%)
    """
    manager = ContextManager()
    status = manager.check_context_status(session_id, model_name, system_prompt, tools)
    return status.usage_percentage


def get_tokens_until_limit(
    session_id: str,
    model_name: str,
    system_prompt: Optional[str] = None,
    tools: Optional[list] = None
) -> int:
    """
    Get how many tokens remain until context limit.

    Args:
        session_id: Session to check
        model_name: Model being used
        system_prompt: System prompt (optional)
        tools: Tool definitions (optional)

    Returns:
        Remaining tokens before hitting limit
    """
    manager = ContextManager()
    status = manager.check_context_status(session_id, model_name, system_prompt, tools)
    return max(0, status.context_limit - status.total_tokens)
