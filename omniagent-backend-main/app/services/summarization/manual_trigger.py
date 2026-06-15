"""
Manual summarization trigger handler.

Self-contained: resolves config, executes, stores events.
Callers pass session_id, user_id, model_id plus pre-loaded state.
"""

import logging
import time
from typing import Any

from app.services.summarization.config_resolver import ConfigResolver
from app.services.summarization.event_store import EventStore
from app.services.summarization.executor import Executor
from app.services.summarization.types import SummarizationResult

logger = logging.getLogger(__name__)


class ManualTriggerHandler:
    """
    Entry point for MANUAL summarization triggered from an API call.

    For AUTO trigger in streaming flows, use AutoTriggerHandler instead.
    """

    @staticmethod
    async def summarize(
        session_id: str,
        user_id: str,
        model_id: str,
        checkpointer: Any,
        config: dict,
        current_messages: list,
    ) -> SummarizationResult:
        """
        Execute manual summarization.

        Args:
            session_id: Session ID to summarize
            user_id: User making the request
            model_id: Model to use for summarization
            checkpointer: Pre-loaded LangGraph checkpointer
            config: Pre-loaded LangGraph config
            current_messages: Pre-loaded messages to summarize

        Returns:
            SummarizationResult with success status and metrics
        """
        # 1. Resolve agent config from database using model_id override
        agent_config = ConfigResolver.resolve(session_id, user_id, model_id)

        # 2. Execute summarization
        result = await Executor.execute(
            session_id=session_id,
            user_id=user_id,
            messages=current_messages,
            agent_config=agent_config,
            checkpointer=checkpointer,
            config=config
        )

        if not result.occurred:
            return result

        # 3. Store events
        await EventStore.store(
            session_id=session_id,
            user_id=user_id,
            result=result,
            user_message_timestamp=time.time(),
            overall_counter=0,
            encrypt_message=False
        )

        logger.info(
            f"Manual summarization complete for {session_id}: "
            f"{result.messages_before} → {result.messages_after} messages"
        )

        return result
