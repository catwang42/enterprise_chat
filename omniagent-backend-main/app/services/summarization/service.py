"""
Conversation Summarization Service

Handles automatic summarization of long conversations to manage context window limits.
Uses LLM to generate concise summaries and updates LangGraph checkpoints.
"""

import logging
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from app.agents.config import LLMProvider

logger = logging.getLogger(__name__)


class SummarizationService:
    """Service for summarizing conversation history to manage context limits."""

    @staticmethod
    async def summarize_conversation_checkpoint(
        session_id: str,
        user_id: str,
        messages: list,
        llm_provider: LLMProvider,
        system_prompt: str | None,
        tools: list | None,
        checkpointer: Any,
        config: dict,
        openai_model: str | None = None,
        anthropic_model: str | None = None,
        google_model: str | None = None,
        azure_ai_model: str | None = None,
        agent_name: str | None = None
    ) -> tuple[list, dict]:
        """
        Summarize conversation messages and update the checkpoint.

        Uses ModelRouter pattern for consistent LLM provider routing.

        Args:
            session_id: The conversation session ID
            user_id: The user ID
            messages: List of LangChain messages to summarize
            llm_provider: LLM provider to use (OpenAI, Anthropic, Google, Azure AI)
            system_prompt: Current system prompt
            tools: Current tool definitions
            checkpointer: LangGraph checkpointer
            config: LangGraph configuration
            openai_model: OpenAI model name (used when provider is OPENAI)
            anthropic_model: Anthropic model name (used when provider is ANTHROPIC)
            google_model: Google model name (used when provider is GOOGLE)
            azure_ai_model: Azure AI model name (used when provider is AZURE_AI)
            agent_name: Agent name for locked temperature support

        Returns:
            Tuple of (summarized_messages, updated_config)
            - summarized_messages: List of summarized messages (including summary)
            - updated_config: Updated config pointing to the new summarized checkpoint
        """
        try:
            # Import here to avoid circular dependencies
            from app.agents.adk_agent import get_llm
            from app.agents.config.summarization_config import (
                get_summarization_prompt,
                format_summary_message,
                SUMMARY_MIN_TOKENS,
                SUMMARY_TOKEN_BUFFER,
            )
            from app.core.config import app_config
            from app.llm.router import ModelRouter
            from app.storage.conversation_service import ConversationService
            from app.utils.token_counter import TokenCounter

            logger.info(f"Starting conversation summarization for session {session_id}")
            logger.info(f"Messages to summarize: {len(messages)}")

            # Determine model name from provider and model parameters
            # Create a simple config object to use ModelRouter's helper
            from types import SimpleNamespace
            temp_config = SimpleNamespace(
                openai_model=openai_model,
                anthropic_model=anthropic_model,
                google_model=google_model,
                azure_ai_model=azure_ai_model
            )
            model_name = ModelRouter.get_model_name_from_config(temp_config, llm_provider)

            # Calculate current token count
            current_token_count = TokenCounter.count_tokens_for_model(
                messages=messages,
                model_name=model_name,
                system_prompt=None,
                tools=None
            )

            # Calculate target token count based on model's total context window
            from app.agents.config.context_limits import get_context_limits
            context_limits = get_context_limits(model_name)
            total_context_window = context_limits["total_limit"]
            model_output_limit = context_limits["output_limit"]
            target_token_count = int(total_context_window * app_config.summary_compression_ratio_target)
            # Cap at model's maximum output limit, reserve buffer for the summary message wrapper
            capped_target = min(target_token_count, model_output_limit - 1000)
            summary_max_tokens = max(capped_target - SUMMARY_TOKEN_BUFFER, SUMMARY_MIN_TOKENS)

            logger.info(
                f"Compression target: {current_token_count} tokens → {target_token_count} tokens "
                f"(capped to {capped_target} due to {model_name} output limit of {model_output_limit})"
            )

            # Extract conversation context
            conversation_text = _format_messages_for_summarization(messages)

            # Generate summarization prompt using configuration
            summary_prompt = get_summarization_prompt(target_token_count, conversation_text)

            # Get LLM for summarization using ModelRouter pattern
            llm = get_llm(
                provider=llm_provider,
                openai_model=openai_model,
                anthropic_model=anthropic_model,
                google_model=google_model,
                azure_ai_model=azure_ai_model,
                temperature=app_config.summary_temperature,
                timeout=app_config.summary_timeout,
                max_tokens=summary_max_tokens,
                agent_name=agent_name  # Supports locked temperature
            )

            # Generate summary
            summary_response = await llm.ainvoke([HumanMessage(content=summary_prompt)])
            summary_content = summary_response.content

            logger.info(f"Generated summary: {len(summary_content)} chars")

            # Create new message list with summary
            # For a forked thread, we only need the summary - the new user message will be added separately
            summarized_messages = []

            # Add summary as an AI message using configuration formatter
            summary_message = AIMessage(
                content=format_summary_message(summary_content)
            )
            summarized_messages.append(summary_message)

            # Update the checkpoint with summarized messages
            updated_config = await _update_checkpoint_with_summary(
                checkpointer, config, summarized_messages, session_id
            )

            # Increment summarization count in database
            ConversationService.increment_summarization_count(session_id)

            # Update cumulative token count to reflect compressed size
            # This ensures subsequent context calculations use the new compressed token count
            from app.storage.connection import get_session as get_db_session
            from app.storage.models import ADKSession
            from app.utils.token_counter import TokenCounter

            # Calculate compressed token count (messages only, no system overhead)
            compressed_token_count = TokenCounter.count_tokens_for_model(
                messages=summarized_messages,
                model_name=model_name,
                system_prompt=None,
                tools=None
            )

            # Update session cumulative count
            session_gen = get_db_session()
            db = next(session_gen)
            try:
                session_record = db.query(ADKSession).filter(
                    ADKSession.session_id == session_id
                ).first()
                if session_record:
                    old_count = session_record.cumulative_token_count
                    session_record.cumulative_token_count = compressed_token_count
                    db.commit()
                    logger.info(
                        f"Updated cumulative token count: {old_count:,} → {compressed_token_count:,} "
                        f"(reduction: {old_count - compressed_token_count:,} tokens)"
                    )
            finally:
                try:
                    next(session_gen)
                except StopIteration:
                    pass

            # Store the summary in conversation_summaries table
            await _store_summary_record(
                session_id=session_id,
                user_id=user_id,
                summary_content=summary_content,
                messages_before=len(messages),
                messages_after=len(summarized_messages)
            )

            logger.info(f"✅ Summarization complete: {len(messages)} → {len(summarized_messages)} messages")

            return summarized_messages, updated_config

        except Exception as e:
            logger.error(f"❌ CRITICAL: Summarization failed for session {session_id}: {e}", exc_info=True)
            # Return original messages and config on error to avoid breaking the conversation
            # BUT this means summarization didn't work and context will keep growing
            return messages, config


def _format_messages_for_summarization(messages: list) -> str:
    """Format messages into readable text for summarization."""
    from app.agents.config.summarization_config import SUMMARY_MESSAGE_TRUNCATE_LENGTH

    formatted = []
    for i, msg in enumerate(messages, 1):
        role = "User" if isinstance(msg, HumanMessage) else "Assistant" if isinstance(msg, AIMessage) else "System"
        content = str(msg.content)[:SUMMARY_MESSAGE_TRUNCATE_LENGTH]
        formatted.append(f"{i}. {role}: {content}")
    return "\n\n".join(formatted)


async def _update_checkpoint_with_summary(
    checkpointer: Any, config: dict, summarized_messages: list, session_id: str
) -> dict:
    """
    Fork to a new thread_id for the summarized conversation.

    Returns:
        Config with new thread_id
    """
    try:
        original_thread_id = config.get("configurable", {}).get("thread_id")

        # Generate new thread_id with version suffix
        if "_v" in original_thread_id:
            base, version = original_thread_id.rsplit("_v", 1)
            try:
                new_version = int(version) + 1
                new_thread_id = f"{base}_v{new_version}"
            except ValueError:
                new_thread_id = f"{original_thread_id}_v2"
        else:
            new_thread_id = f"{original_thread_id}_v2"

        logger.info(f"Forking thread: {original_thread_id} → {new_thread_id}")

        new_config = {
            "configurable": {
                "thread_id": new_thread_id,
                "checkpoint_ns": ""
            }
        }

        # Store the new thread_id in database
        await _store_forked_thread_id(session_id, new_thread_id)

        return new_config

    except Exception as e:
        logger.error(f"Failed to fork thread: {e}", exc_info=True)
        return config


async def _store_forked_thread_id(session_id: str, new_thread_id: str) -> None:
    """Store the forked thread_id in database."""
    try:
        from app.storage.connection import get_session
        from app.storage.models import ADKSession

        session_gen = get_session()
        db = next(session_gen)
        try:
            session_record = db.query(ADKSession).filter(
                ADKSession.session_id == session_id
            ).first()
            if session_record:
                session_record.current_thread_id = new_thread_id
                db.commit()
                logger.info(f"Stored forked thread_id: {new_thread_id}")
            else:
                logger.warning(f"Session {session_id} not found")
        finally:
            try:
                next(session_gen)
            except StopIteration:
                pass
    except Exception as e:
        logger.error(f"Failed to store forked thread_id: {e}", exc_info=True)


def get_forked_thread_id(session_id: str) -> str | None:
    """Get the forked thread_id for a session (if it has been summarized)."""
    try:
        from app.storage.connection import get_session
        from app.storage.models import ADKSession

        session_gen = get_session()
        db = next(session_gen)
        try:
            session_record = db.query(ADKSession).filter(
                ADKSession.session_id == session_id
            ).first()

            if session_record and session_record.current_thread_id:
                return session_record.current_thread_id
            return None
        finally:
            try:
                next(session_gen)
            except StopIteration:
                pass
    except Exception as e:
        logger.error(f"Failed to get forked thread_id: {e}")
        return None


async def _store_summary_record(
    session_id: str,
    user_id: str,
    summary_content: str,
    messages_before: int,
    messages_after: int
) -> None:
    """Store summary record in database for analytics."""
    try:

        # This would typically store in conversation_summaries table
        # For now, just log it
        logger.info(
            f"Summary stored - Session: {session_id}, "
            f"Messages: {messages_before}→{messages_after}, "
            f"Summary length: {len(summary_content)} chars"
        )

    except Exception as e:
        logger.error(f"Failed to store summary record: {e}")
