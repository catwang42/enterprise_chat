"""
Event store for summarization.

Stores summarization events to conversation_messages table.
"""

import json
import logging

from app.storage.conversation_service import ConversationService

logger = logging.getLogger(__name__)


class EventStore:
    """Stores summarization events to database."""

    @staticmethod
    async def store(
        session_id: str,
        user_id: str,
        result: any,  # SummarizationResult from types.py
        user_message_timestamp: float,
        overall_counter: int,
        encrypt_message: bool = False,
        model_id: str | None = None,
    ) -> int:
        """
        Store summarization event to database as a single combined message.

        Args:
            session_id: Session ID
            user_id: User ID
            result: SummarizationResult with all metrics
            user_message_timestamp: Base timestamp for sequencing
            overall_counter: Counter for timestamp sequencing (will be incremented)
            encrypt_message: Whether to encrypt message content

        Returns:
            Updated overall_counter after storing the event
        """
        from app.streaming.storage import ConversationManager

        thinking_offset = 0
        timestamp = ConversationManager.calculate_timestamp(
            user_message_timestamp, thinking_offset, overall_counter
        )
        overall_counter += 1

        tokens_before = result.tokens_before or 0
        tokens_after = result.tokens_after or 0
        compression_ratio = round(tokens_before / tokens_after, 3) if tokens_after else 0

        start_json = json.dumps({
            "messages_count": result.messages_before,
            "tokens_before": tokens_before,
            "status": "completed"
        })
        result_json = json.dumps({
            "tokens_after": tokens_after,
            "content": result.summary_message or "",
            "compression_ratio": compression_ratio
        })
        content = f"<summarization-start>{start_json}</summarization-start><summarization-result>{result_json}</summarization-result>"

        metadata = {
            "messages_count": result.messages_before,
            "tokens_before": tokens_before,
            "tokens_after": tokens_after,
            "status": "completed",
            "compression_ratio": compression_ratio
        }

        ConversationService.add_message(
            session_id=session_id,
            role="assistant",
            content=content,
            timestamp=timestamp,
            user_id=user_id,
            token_count=0,
            message_type="summarization_start",
            metadata_json=metadata,
            update_cumulative_count=False,
            encryption_enabled=encrypt_message,
            model_id=model_id,
        )

        logger.info(f"Stored summarization event for session {session_id}")

        return overall_counter
