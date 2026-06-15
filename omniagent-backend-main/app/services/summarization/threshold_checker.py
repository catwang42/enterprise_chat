"""
Threshold checker for auto-triggered summarization.

Single source of truth for checking if summarization should trigger based on context usage.
"""

import logging
from typing import Any

from app.core.config import app_config
from app.services.summarization.types import SummarizationCheck
from app.storage.conversation_service import ConversationService
from app.utils.context_manager import ContextManager

logger = logging.getLogger(__name__)


class ThresholdChecker:
    """Checks if summarization threshold is reached."""

    @staticmethod
    async def check_if_needed(
        thread_id: str,
        model_name: str,
        system_prompt: str | None,
        tools: list | None
    ) -> Any:  # SummarizationCheck
        """
        Check if summarization should trigger based on context usage.

        This is the SINGLE source of truth for threshold checking.
        Uses ContextManager to check 85% threshold.

        Args:
            thread_id: Session ID
            model_name: LLM model name for token counting
            system_prompt: System prompt (included in token count)
            tools: Available tools (included in token count)

        Returns:
            SummarizationCheck with metrics
        """

        # Create context manager with configured thresholds
        context_manager = ContextManager(
            warning_threshold=app_config.summarization_warning_threshold,
            summarization_threshold=app_config.summarization_threshold,
            critical_threshold=app_config.summarization_critical_threshold
        )

        # Check threshold
        should_trigger, context_status = context_manager.should_trigger_summarization(
            session_id=thread_id,
            model_name=model_name,
            system_prompt=system_prompt,
            tools=tools
        )

        # Get current message count
        messages_count = ConversationService.get_message_count(thread_id)

        logger.debug(
            f"Summarization check for {thread_id}: "
            f"should_trigger={should_trigger}, "
            f"usage={context_status.usage_percentage:.1f}%, "
            f"tokens={context_status.total_tokens}/{context_status.context_limit}, "
            f"messages={messages_count}"
        )

        return SummarizationCheck(
            should_trigger=should_trigger,
            messages_count=messages_count,
            tokens_before=context_status.total_tokens,
            context_status=context_status
        )
