"""
State loader for summarization.

Loads conversation state including checkpointer, config, and messages.
"""

import logging
from typing import Any

from app.services.summarization.service import get_forked_thread_id

logger = logging.getLogger(__name__)


class StateLoader:
    """Loads conversation state for summarization."""

    @staticmethod
    async def load(
        session_id: str,
        checkpointer: Any | None = None,
        config: dict | None = None
    ) -> tuple[Any, dict, list]:
        """
        Load conversation state (checkpointer, config, messages).

        Handles forked thread_id lookup (session_id → session_id_v2).

        Args:
            session_id: Base session ID
            checkpointer: Optional existing checkpointer (if None, will create)
            config: Optional existing config (if None, will create)

        Returns:
            Tuple of (checkpointer, config, messages)
        """
        # Get forked thread_id if it exists
        forked_thread_id = get_forked_thread_id(session_id)
        thread_id = forked_thread_id if forked_thread_id else session_id

        logger.debug(f"Loading state for session {session_id} (thread_id={thread_id})")

        # If checkpointer and config not provided, create them
        if not checkpointer:
            checkpointer = await StateLoader._create_checkpointer(session_id)

        if not config:
            config = {
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": ""
                }
            }

        # Load messages from checkpoint
        messages = await StateLoader._load_messages_from_checkpoint(checkpointer, config)

        return checkpointer, config, messages

    @staticmethod
    async def _create_checkpointer(session_id: str) -> Any:  # noqa: ARG004
        """Create checkpointer for session."""
        from app.streaming.state_management import get_checkpointer

        return await get_checkpointer()

    @staticmethod
    async def _load_messages_from_checkpoint(checkpointer: Any, config: dict) -> list:
        """Load messages from checkpoint."""
        try:
            state_snapshot = await checkpointer.aget(config)
            if state_snapshot and state_snapshot.values:
                messages = state_snapshot.values.get("messages", [])
                logger.debug(f"Loaded {len(messages)} messages from checkpoint")
                return messages
        except Exception as e:
            logger.warning(f"Could not load messages from checkpoint: {e}")

        return []
