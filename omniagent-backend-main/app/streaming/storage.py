"""
Storage and database operations for streaming conversations.

This module consolidates all storage-related functionality including:
- Conversation message storage and tracking
- Immediate storage of responses, tool events, and thinking blocks
- Database connection management
- Error-related database operations
"""

import logging
import time
import traceback
from typing import Any, Optional

from app.storage.conversation_service import ConversationService
from app.core.config import app_config
from app.agents.config.permissions import should_redact_conversation_messages_for

# Import dependencies
try:
    from app.utils.conversation_utils import (
        store_conversation_messages,
        store_conversation_messages_minimal,
    )
except ImportError:
    store_conversation_messages = None
    store_conversation_messages_minimal = None

logger = logging.getLogger(__name__)


def _ensure_cached_overhead(state: Any) -> tuple[int | None, int | None]:
    """
    Lazily compute and cache the agent's system prompt + tool schema token estimates
    on the state. Agent config is fixed per chat request, so this runs at most once.
    Returns (system_tokens, tools_tokens); either may be None if unavailable.
    """
    if state._overhead_computed:
        return state.cached_system_tokens, state.cached_tools_tokens

    try:
        if state.system_prompt or state.tools:
            from app.utils.token_counter import TokenCounter
            if state.system_prompt:
                state.cached_system_tokens = TokenCounter.count_tokens_for_model(
                    messages=[], model_name=state.model_name,
                    system_prompt=state.system_prompt, tools=None,
                )
            if state.tools:
                state.cached_tools_tokens = TokenCounter.count_tokens_for_model(
                    messages=[], model_name=state.model_name,
                    system_prompt=None, tools=state.tools,
                )
    except Exception as e:
        logger.warning(f"Failed to compute overhead token estimates: {e}")

    state._overhead_computed = True
    return state.cached_system_tokens, state.cached_tools_tokens


class ConversationManager:
    """Manages conversation storage and message tracking."""

    @staticmethod
    def store_message(
        session_id: str, role: str, content: str, timestamp: float, user_id: str,
        agent_type: str | None = None, model_id: str | None = None,
            message_type: str | None = None,
            api_token_usage: dict | None = None,
        system_tokens: int | None = None,
        tools_tokens: int | None = None,
    ) -> int:
        """
        Store a single message to the database.

        When api_token_usage is provided, its output_tokens value is used as the row's
        token_count so the session's cumulative count tracks actual billed output rather
        than an estimated content length. Falls back to estimation otherwise.

        Returns:
            int: Token count for the stored message
        """
        try:
            token_count = ConversationService.add_message(
                session_id=session_id, role=role, content=content,
                timestamp=timestamp, user_id=user_id,
                encryption_enabled=should_redact_conversation_messages_for(agent_type),
                model_id=model_id,
                message_type=message_type,
                api_token_usage=api_token_usage,
                system_tokens=system_tokens,
                tools_tokens=tools_tokens,
            )
            logger.debug("🔍 TRACE: Successfully stored message to database (tokens: %d)", token_count)
            return token_count
        except Exception as db_error:
            logger.error("🚨 DATABASE ERROR: %s: %s", type(db_error).__name__, db_error)
            logger.error(traceback.format_exc())
            raise

    @staticmethod
    def calculate_timestamp(base_timestamp: float, thinking_offset: float, counter: int) -> float:
        """Calculate timestamp for messages with proper sequencing."""
        # Import here to avoid circular imports
        from .constants import StreamingConfig
        cfg = StreamingConfig.TIMESTAMPS
        return base_timestamp + thinking_offset + cfg["base_increment"] + (counter * cfg["base_increment"])

    @staticmethod
    def store_and_track_message(state: Any, role: str, content: str, response_type: str) -> int:
        """
        Store a message and track it in the state.

        Consumes state.last_api_token_usage if present so exactly one row per API call
        uses the provider's actual output_tokens as its token_count. Clears it after
        consumption so subsequent writes for the same API call fall back to estimation.

        Returns:
            int: Token count for the stored message
        """
        # Import here to avoid circular imports
        from .constants import StreamingConfig

        # NOTE: Encryption is handled by add_message via encryption_enabled flag
        # Do NOT pre-encrypt here to avoid double encryption

        thinking_offset = StreamingConfig.TIMESTAMPS["thinking_offset"] if state.extracted_thinking_content else 0
        timestamp = ConversationManager.calculate_timestamp(
            state.user_message_timestamp, thinking_offset, state.overall_counter
        )

        api_token_usage = state.last_api_token_usage
        state.last_api_token_usage = None

        system_tokens, tools_tokens = _ensure_cached_overhead(state)

        token_count = ConversationManager.store_message(
            state.thread_id, role, content, timestamp, state.request.user_id, state.request.agent_type,
            model_id=getattr(state, "model_name", None),
            api_token_usage=api_token_usage,
            system_tokens=system_tokens,
            tools_tokens=tools_tokens,
        )

        state.stored_responses.append({
            "content": content, "timestamp": timestamp, "type": response_type, "token_count": token_count
        })
        state.overall_counter += 1

        return token_count


class StorageManager:
    """Manages immediate storage of various content types to database."""

    @staticmethod
    def _extract_tool_info(tool_event: dict) -> tuple[str, str]:
        """Extract tool name and content from tool event."""
        event_type = tool_event.get("type")
        parts = tool_event.get("content", {}).get("parts", [])

        if not parts:
            return "unknown", ""

        if event_type == "tool_call" and "function_call" in parts[0]:
            func_call = parts[0]["function_call"]
            tool_name = func_call.get("name", "unknown")
            args = func_call.get("args", {})
            return tool_name, f"[TOOL:{tool_name}] Called with args: {args}"

        if event_type == "tool_response" and "function_response" in parts[0]:
            func_response = parts[0]["function_response"]
            tool_name = func_response.get("name", "unknown")
            result = func_response.get("response", {}).get("result", "")
            # Store tool response as-is (don't process S3 URLs here)
            # S3 URL processing happens in agent's final response
            return tool_name, f"[TOOL:{tool_name}] {result}"

        return "unknown", ""

    @staticmethod
    def create_token_count_update_event(state: Any) -> Optional[str]:
        """
        Create a token count update event for real-time frontend updates.

        Returns:
            JSON event string with updated token counts, or None if calculation fails
        """
        try:
            from app.storage.conversation_service import ConversationService
            from .events import EventFactory, ResponseEventProcessor

            # Calculate total context tokens (messages + system overhead)
            cumulative_token_count = ConversationService.calculate_total_context_tokens(
                session_id=state.thread_id,
                model_name=state.model_name,
                system_prompt=state.system_prompt,
                tools=state.tools
            )

            # Calculate token breakdown (system, tools). overhead = system + tools and is
            # no longer emitted separately — the FE derives it from the two sub-fields.
            _overhead, system_tokens, tools_tokens = ResponseEventProcessor.calculate_token_breakdown(
                state, cumulative_token_count
            )

            # Get summarization count using existing helper
            summarization_count = ConversationService.get_summarization_count(state.thread_id)

            # Create token count event with full breakdown
            token_event = EventFactory.create_token_count_event(
                session_id=state.thread_id,
                cumulative_token_count=cumulative_token_count,
                system_tokens=system_tokens,
                tools_tokens=tools_tokens,
                summarization_count=summarization_count,
                latest_actual_input_tokens=getattr(state, "latest_actual_input_tokens", None),
                latest_actual_output_tokens=getattr(state, "latest_actual_output_tokens", None),
            )

            return EventFactory.create_json_event(token_event)

        except Exception as e:
            logger.warning(f"Failed to create token count update event: {e}")
            return None

    @staticmethod
    async def store_response_immediately(
        state: Any,
        response_content: str,
        response_type: str = "assistant"
    ) -> Optional[str]:
        """
        Store an individual AI response immediately to the database.

        Returns:
            Token count event JSON if storage succeeded, None otherwise
        """
        if not (state.immediate_storage_enabled and response_content.strip()):
            return None

        try:
            logger.debug("🔍 TRACE: Storing response immediately for session %s - %d chars", state.thread_id, len(response_content))

            # Process S3 URLs before storing
            # Use direct S3 processing to ensure consistent iframe conversion
            from app.utils.s3_utils import process_s3_urls_in_text
            from app.utils.text_processing_utils import URLDetector

            response_stripped = response_content.strip()
            tile_id = getattr(state.request, "agent_type", None) if state else None
            if URLDetector.has_s3_url(response_stripped, image_only=False):
                logger.info("🎨 Processing S3 URLs in response before storage")
                processed_content = process_s3_urls_in_text(response_stripped, tile_id=tile_id)
            else:
                processed_content = response_stripped

            token_count = ConversationManager.store_and_track_message(state, response_type, processed_content, response_type)
            state.response_counter += 1

            # Track token count for this response
            state.current_response_token_count += token_count
            logger.info("🔧 Immediately stored %s response: %d chars (%d tokens)", response_type, len(response_content), token_count)

            # Create and return token count event for real-time update
            return StorageManager.create_token_count_update_event(state)

        except Exception as e:
            logger.error("Error in immediate response storage: %s", e)
            return None

    @staticmethod
    async def store_tool_event_immediately(state: Any, tool_event: dict) -> Optional[str]:
        """
        Store a tool event immediately to the database.

        Returns:
            Token count event JSON if storage succeeded, None otherwise
        """
        if not state.immediate_storage_enabled:
            return None

        try:
            tool_name, tool_content = StorageManager._extract_tool_info(tool_event)

            if tool_content:
                response_type = f'tool_{tool_event.get("type", "unknown")}'
                ConversationManager.store_and_track_message(state, "assistant", tool_content, response_type)
                state.tool_counter += 1
                logger.info("🔧 Immediately stored %s %s: %d chars", tool_event.get('type'), tool_name, len(tool_content))

                # Create and return token count event for real-time update
                return StorageManager.create_token_count_update_event(state)
            else:
                logger.warning("⚠️ Skipped storing tool event %s: empty content", tool_name)
                return None

        except Exception as e:
            logger.error("Error in immediate tool event storage: %s", e)
            return None

    @staticmethod
    async def store_thinking_block_immediately(
        state: Any,
        thinking_content: str,
        *,
        is_extended_thinking: bool = False
    ) -> None:
        """Store a thinking block immediately to the database with proper chronological timestamp."""
        if not (state.immediate_storage_enabled and thinking_content.strip()):
            return

        try:
            thinking_content_formatted = f"[THINKING] {thinking_content.strip()}"

            # Import here to avoid circular imports
            from .constants import StreamingConfig

            if is_extended_thinking:
                thinking_offset = StreamingConfig.TIMESTAMPS["thinking_offset"]
                thinking_timestamp = ConversationManager.calculate_timestamp(
                    state.user_message_timestamp, thinking_offset, state.overall_counter
                )
            else:
                # Non-extended thinking: appears right after user message
                thinking_timestamp = state.user_message_timestamp + StreamingConfig.TIMESTAMPS["thinking_offset"]

            ConversationManager.store_message(
                state.thread_id, "assistant", thinking_content_formatted, thinking_timestamp, state.request.user_id, state.request.agent_type,
                message_type="thinking_block",
            )

            state.stored_responses.append({
                "content": thinking_content_formatted,
                "timestamp": thinking_timestamp,
                "type": "thinking_block",
                "token_count": 0  # Thinking blocks don't count toward response tokens
            })

            if is_extended_thinking:
                state.overall_counter += 1

            mode = "EXTENDED" if is_extended_thinking else "NON-EXTENDED"
            logger.info("🔧 Immediately stored %s thinking block: %d chars at timestamp %s", mode, len(thinking_content), thinking_timestamp)

        except Exception as e:
            logger.error("Error in immediate thinking block storage: %s", e)


class ConversationProcessor:
    """Handles conversation processing and finalization."""

    @staticmethod
    async def get_thinking_content(state: Any, accumulated_content: str) -> tuple[str, str]:
        """Get final response and extracted thinking content."""
        # Local import to avoid circular dependency
        from app.agents.conversation_flow import process_final_response

        if state.extracted_thinking_content:
            logger.info(f"🔧 Using captured thinking content from streaming: {len(state.extracted_thinking_content)} chars")
            extracted_thinking = state.extracted_thinking_content
            final_response, _ = await process_final_response(
                accumulated_content, state.request, thinking_streamed_in_realtime=state.thinking_streamed_in_realtime
            )
            return final_response, extracted_thinking
        return await process_final_response(
            accumulated_content, state.request, thinking_streamed_in_realtime=state.thinking_streamed_in_realtime
        )

    @staticmethod
    def has_stored_responses_during_streaming(state: Any) -> bool:
        """Check if responses were already stored during streaming."""
        return bool(state.stored_responses)

    @staticmethod
    def has_thinking_blocks_stored(state: Any) -> bool:
        """Check if thinking blocks were already stored during streaming."""
        return any(response.get("type") == "thinking_block" for response in state.stored_responses)

    @staticmethod
    def has_tool_events_stored(state: Any) -> bool:
        """Check if tool events were stored during streaming."""
        return any(response.get("type", "").startswith("tool_") for response in state.stored_responses)

    @staticmethod
    def has_assistant_responses_stored(state: Any) -> bool:
        """Check if assistant responses were already stored during streaming."""
        return any(response.get("type") == "assistant" for response in state.stored_responses)

    @staticmethod
    async def store_minimal_conversation(state: Any, extracted_thinking: str, *, skip_final: bool = True) -> None:
        """Store conversation using minimal approach when responses were already stored."""
        thinking_blocks_already_stored = ConversationProcessor.has_thinking_blocks_stored(state)

        if store_conversation_messages_minimal:
            # Check if user message was already stored immediately
            store_user_msg = not getattr(state, 'user_message_stored', False)

            await store_conversation_messages_minimal(
                thread_id=state.thread_id,
                user_content=state.user_content,
                user_message_timestamp=state.user_message_timestamp,
                request=state.request,
                tool_call_events=state.tool_call_events,
                extracted_thinking_content=extracted_thinking,
                extracted_thinking_blocks=state.extracted_thinking_blocks,
                skip_final_response=skip_final,
                thinking_blocks_already_stored=thinking_blocks_already_stored,
                store_user_message=store_user_msg,  # Skip if already stored
                model_name=state.model_name,
                system_prompt=state.system_prompt,
                tools=state.tools
            )

    @staticmethod
    async def store_final_response_if_needed(state: Any, final_response: str) -> None:
        """Store final response separately if assistant responses weren't already stored."""
        if not (final_response and final_response.strip() and
                not ConversationProcessor.has_assistant_responses_stored(state)):
            if ConversationProcessor.has_assistant_responses_stored(state):
                logger.info("🔧 Skipped storing final response - assistant responses already stored during streaming")
            return

        # Import here to avoid circular imports
        from .constants import StreamingConfig
        cfg = StreamingConfig.TIMESTAMPS
        # NOTE: Encryption is handled by add_message via encryption_enabled flag
        # Do NOT pre-encrypt here to avoid double encryption

        final_timestamp = (
            state.user_message_timestamp + cfg["final_response_base"] +
            (len(state.stored_responses) * cfg["final_response_increment"])
        )
        ConversationManager.store_message(
            state.thread_id, "assistant", final_response, final_timestamp, state.request.user_id, state.request.agent_type,
            model_id=getattr(state, "model_name", None),
        )
        logger.info("🔧 Stored final response since no assistant responses were stored during streaming")

    @staticmethod
    async def store_traditional_conversation(state: Any, final_response: str, extracted_thinking: str) -> None:
        """Store conversation using traditional approach."""
        if store_conversation_messages:
            # Check if user message was already stored immediately
            store_user_msg = not getattr(state, 'user_message_stored', False)

            await store_conversation_messages(
                thread_id=state.thread_id,
                user_content=state.user_content,
                user_message_timestamp=state.user_message_timestamp,
                request=state.request,
                tool_call_events=state.tool_call_events,
                final_response=final_response,
                extracted_thinking_content=extracted_thinking,
                store_user_message=store_user_msg,  # Skip if already stored
                model_name=state.model_name,
                system_prompt=state.system_prompt,
                tools=state.tools
            )


class DatabaseManager:
    """Handles database connection setup and management."""

    @staticmethod
    async def setup_database_connection() -> Any:
        """
        Set up database connection for conversation storage.

        Returns the resilient checkpointer which handles transient failures automatically.
        Raises an error if connection cannot be established after retries.

        Returns:
            ResilientPostgresSaver: Checkpointer with retry logic

        Raises:
            RuntimeError: If database connection fails after all retries
        """
        try:
            # Import here to avoid circular imports
            from .agent_config import get_checkpointer_context
            checkpointer = await get_checkpointer_context()
            logger.info("Database connection set up successfully for LangGraph checkpointer")
            return checkpointer
        except Exception as db_error:
            # Log as ERROR (not warning) since this is a real failure
            logger.error(f"Database connection failed after retries: {db_error}")
            raise RuntimeError(
                f"Failed to establish database connection for checkpointing: {db_error}"
            )


class ErrorStorageManager:
    """Handles database storage operations for error handling."""

    @staticmethod
    async def store_summary_to_database(state: Any, summary_content: str, user_id: str, agent_type: str | None = None) -> None:
        """Store AI summary to database for persistence."""
        if not (state and hasattr(state, "request")):
            return

        try:
            # Import here to avoid circular imports
            from .constants import StreamingConfig

            cfg = StreamingConfig.TIMESTAMPS
            summary_timestamp = (
                state.user_message_timestamp + cfg["summary_offset"] +
                (state.overall_counter * cfg["base_increment"])
            )

            ConversationService.add_message(
                session_id=state.thread_id,
                role="assistant",
                content=summary_content,
                timestamp=summary_timestamp,
                user_id=state.request.user_id,
                encryption_enabled=should_redact_conversation_messages_for(agent_type),
                model_id=getattr(state, "model_name", None),
            )
            logger.info("🔧 PERSISTENCE: Stored recursion error AI summary to database")
        except Exception as e:
            logger.error(f"Failed to store recursion error summary: {e}")

    @staticmethod
    async def store_notification_if_needed(state: Any, error_type: str, user_message: str, user_id: str) -> None:
        """Store system notification to database if needed."""
        if not (state and hasattr(state, "request") and error_type in ["recursion_limit", "recursion_limit_with_summary"]):
            return

        try:
            # Import here to avoid circular imports
            from .constants import StreamingConfig

            cfg = StreamingConfig.TIMESTAMPS
            notification_timestamp = (
                state.user_message_timestamp + cfg["notification_offset"] +
                (state.overall_counter * cfg["base_increment"])
            )
            notification_content = f"📌 **System Notice**: {user_message}"
            ConversationService.add_message(
                session_id=state.thread_id,
                role="assistant",
                content=notification_content,
                timestamp=notification_timestamp,
                user_id=state.request.user_id,
                encryption_enabled=should_redact_conversation_messages_for(getattr(state.request, "agent_type", None)),
                model_id=getattr(state, "model_name", None),
            )
            logger.info("🔧 PERSISTENCE: Stored recursion error notification to database")
        except Exception as e:
            logger.error(f"Failed to store recursion error notification: {e}")


async def handle_final_cleanup(
    state: Any,
    accumulated_content: str = ""
) -> None:
    """Handle final cleanup and conversation storage."""
    try:
        logger.info(f"Starting final cleanup for thread {state.thread_id}")

        if state.conversation_stored:
            logger.info(f"Conversation already stored for thread {state.thread_id}, skipping storage")
            return

        # Get thinking content and final response
        final_response, extracted_thinking = await ConversationProcessor.get_thinking_content(state, accumulated_content)

        # Choose storage strategy based on what was already stored during streaming
        if ConversationProcessor.has_stored_responses_during_streaming(state):
            logger.info(f"🔧 Found {len(state.stored_responses)} responses already stored during streaming - using smart final cleanup")
            await ConversationProcessor.store_minimal_conversation(state, extracted_thinking, skip_final=True)
        elif ConversationProcessor.has_tool_events_stored(state):
            logger.info("🔧 Tool events already stored during streaming - using minimal cleanup for consistency")
            await ConversationProcessor.store_minimal_conversation(state, extracted_thinking, skip_final=False)
            await ConversationProcessor.store_final_response_if_needed(state, final_response)
        else:
            logger.info("🔧 No individual responses stored during streaming - using traditional final cleanup")
            await ConversationProcessor.store_traditional_conversation(state, final_response, extracted_thinking)

        state.conversation_stored = True
        state.cleanup()
        logger.info(f"Successfully completed final cleanup and memory cleanup for thread {state.thread_id}")

    except Exception as cleanup_error:
        logger.error(f"Error during final cleanup for thread {state.thread_id}: {cleanup_error}")
        try:
            state.cleanup()
        except Exception:
            logger.error(f"Failed to cleanup EventStreamState memory for thread {state.thread_id}")
