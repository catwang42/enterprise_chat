"""
Summarization executor.

Orchestrates SummarizationService calls and tracks metrics.
"""

import logging
from typing import Any

from langchain_core.messages import AIMessage

from app.services.summarization.service import SummarizationService
from app.utils.token_counter import TokenCounter

logger = logging.getLogger(__name__)

SUMMARY_MESSAGE_MARKER = "Context Summary Generated"


class Executor:
    """Executes summarization via SummarizationService."""

    @staticmethod
    async def execute(
        session_id: str,
        user_id: str,
        messages: list,
        agent_config: Any,  # AgentConfiguration
        checkpointer: Any,
        config: dict
    ) -> Any:  # SummarizationResult from types.py
        """
        Execute summarization and return result with all metrics.

        Orchestrates SummarizationService call and tracks:
        - Messages before/after
        - Tokens before/after
        - Summary message extraction
        - New thread_id from config

        Args:
            session_id: Session ID
            user_id: User ID
            messages: Messages to summarize
            agent_config: AgentConfiguration with model settings
            checkpointer: LangGraph checkpointer
            config: LangGraph config

        Returns:
            SummarizationResult with success status and all metrics
        """
        from app.services.summarization.types import SummarizationResult

        try:
            # Track metrics before
            messages_before = len(messages)
            tokens_before = TokenCounter.count_tokens_for_model(
                messages=messages,
                model_name=agent_config.model_name,
                system_prompt=agent_config.system_prompt,
                tools=None  # Tools not tracked in manual summarization
            )

            # Extract agent name for locked temperature support
            agent_name = agent_config.agent_name

            # Call SummarizationService
            summarized_messages, updated_config = await SummarizationService.summarize_conversation_checkpoint(
                session_id=session_id,
                user_id=user_id,
                messages=messages,
                llm_provider=agent_config.llm_provider,
                system_prompt=agent_config.system_prompt,
                tools=None,  # Tools not tracked in manual summarization
                checkpointer=checkpointer,
                config=config,
                openai_model=agent_config.openai_model,
                anthropic_model=agent_config.anthropic_model,
                google_model=agent_config.google_model,
                azure_ai_model=agent_config.azure_ai_model,
                agent_name=agent_name
            )

            # Track metrics after
            messages_after = len(summarized_messages)
            tokens_after = TokenCounter.count_tokens_for_model(
                messages=summarized_messages,
                model_name=agent_config.model_name,
                system_prompt=agent_config.system_prompt,
                tools=None
            )

            # Extract summary message
            summary_message = Executor._extract_summary_message(summarized_messages)

            # Extract new thread_id from config
            new_thread_id = updated_config.get("configurable", {}).get("thread_id")

            logger.info(
                f"Summarization complete for {session_id}: "
                f"{messages_before} → {messages_after} messages, "
                f"{tokens_before} → {tokens_after} tokens"
            )

            return SummarizationResult(
                occurred=True,
                summary_message=summary_message,
                messages_before=messages_before,
                messages_after=messages_after,
                tokens_before=tokens_before,
                tokens_after=tokens_after,
                new_thread_id=new_thread_id,
                new_config=updated_config,
                summarized_messages=summarized_messages
            )

        except Exception as e:
            logger.error(f"Summarization execution failed: {e}", exc_info=True)
            return SummarizationResult(
                occurred=False,
                reason=str(e)
            )

    @staticmethod
    def _extract_summary_message(summarized_messages: list) -> str | None:
        """
        Extract the summary message from summarization results.

        Looks for AIMessage containing the summary marker text.
        """
        for msg in summarized_messages:
            if isinstance(msg, AIMessage):
                if SUMMARY_MESSAGE_MARKER in str(msg.content):
                    logger.debug(f"Found summary message: {len(msg.content)} chars")
                    return msg.content

        logger.warning(
            f"Could not extract summary message from {len(summarized_messages)} messages. "
            f"Message types: {[type(m).__name__ for m in summarized_messages]}"
        )
        return None
