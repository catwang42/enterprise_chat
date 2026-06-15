"""
Event creation and processing for LangGraph streaming integration.
"""

import asyncio
import json
import logging
import time
import traceback
from collections.abc import AsyncGenerator
from typing import Any

from .content_processing import ContentProcessor
from .tool_management import ToolCallMonitor, ToolEventHandlers
from .visualization import VisualizationManager

# Import dependencies at module level
try:
    from .extended_thinking import CacheManager
except ImportError:
    # Graceful fallback for missing dependencies
    CacheManager = None

logger = logging.getLogger(__name__)

# Constants
DEBUG_PREVIEW_LENGTH = 100
THINKING_TIMESTAMP_OFFSET = 0.1


def _normalize_content(content: Any) -> str:
    """Normalize LLM response content to a plain string.

    The Responses API (used by gpt-5.4-pro) returns content as a list of
    content blocks like [{'type': 'output_text', 'text': '...', 'index': 0}]
    instead of a plain string.  This helper extracts the text parts so the
    rest of the pipeline can treat all content uniformly.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and "text" in item:
                parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
        if parts:
            return "".join(parts)
    return str(content) if content else ""


class EventFactory:
    """Factory class for creating various event types."""

    @staticmethod
    def create_event_content(text: str, role: str = "assistant") -> dict:
        """Create standard event content structure."""
        return {
            "role": role,
            "parts": [{"text": text}]
        }

    @staticmethod
    def create_agent_response_event(text: str, session_id: str) -> dict:
        """Create a standard agent response event."""
        return {
            "type": "agent_response",
            "content": EventFactory.create_event_content(text),
            "session_id": session_id
        }

    @staticmethod
    def create_json_event(event_data: dict) -> str:
        """Create a JSON string representation of an event."""
        return json.dumps(event_data, default=str) + "\n"

    @staticmethod
    def create_session_init_event(thread_id: str) -> dict:
        """Create the initial session event sent to the frontend."""
        return {
            "type": "session_init",
            "session_id": thread_id,
            "content": {
                "parts": []
            }
        }

    @staticmethod
    def create_final_response_event(
        final_response: str,
        thread_id: str,
        token_count: int = None,
        cumulative_token_count: int = None,
        summarization_count: int = None,
        system_tokens: int = None,
        tools_tokens: int = None,
    ) -> dict:
        """Create the final response event for the frontend."""
        event = {
            "content": {
                "role": "assistant",
                "parts": [{"text": final_response}]
            },
            "session_id": thread_id,
            "final": True
        }
        # Add token count metadata if available
        if any(x is not None for x in [token_count, cumulative_token_count, summarization_count, system_tokens, tools_tokens]):
            event["metadata"] = {}
            if token_count is not None:
                event["metadata"]["token_count"] = token_count
            if cumulative_token_count is not None:
                event["metadata"]["cumulative_token_count"] = cumulative_token_count
            if system_tokens is not None:
                event["metadata"]["system_tokens"] = system_tokens
            if tools_tokens is not None:
                event["metadata"]["tools_tokens"] = tools_tokens
            if summarization_count is not None:
                event["metadata"]["summarization_count"] = summarization_count

            logger.debug("🚀 SENDING TO FRONTEND - system: %s, tools: %s",
                        event["metadata"].get("system_tokens"),
                        event["metadata"].get("tools_tokens"))
        return event

    @staticmethod
    def create_token_count_event(
        session_id: str,
        cumulative_token_count: int = None,
        system_tokens: int = None,
        tools_tokens: int = None,
        summarization_count: int = None,
        latest_actual_input_tokens: int = None,
        latest_actual_output_tokens: int = None,
    ) -> dict:
        """Create a token count metadata event for the frontend."""
        event = {
            "type": "token_count",
            "session_id": session_id,
            "cumulative_token_count": cumulative_token_count,
        }
        # Add optional breakdown fields if available
        if system_tokens is not None:
            event["system_tokens"] = system_tokens
        if tools_tokens is not None:
            event["tools_tokens"] = tools_tokens
        if summarization_count is not None:
            event["summarization_count"] = summarization_count
        # Actuals from the most recent API call. Together they represent the true
        # context-window state (vs the estimation-based cumulative_token_count):
        # - latest_actual_input_tokens: prompt size the model just saw
        # - latest_actual_output_tokens: response that's now in context for the next call
        if latest_actual_input_tokens is not None:
            event["latest_actual_input_tokens"] = latest_actual_input_tokens
        if latest_actual_output_tokens is not None:
            event["latest_actual_output_tokens"] = latest_actual_output_tokens
        return event

    @staticmethod
    def create_structured_output_event(thinking_content: str, response_content: str, session_id: str) -> dict:
        """Create a structured output event with thinking and response."""
        return {
            "type": "structured_output",
            "thinking_block": {
                "type": "thinking_block",
                "content": EventFactory.create_event_content(f"[THINKING_BLOCK]{thinking_content}[/THINKING_BLOCK]"),
                "session_id": session_id
            },
            "response": {
                "type": "agent_response",
                "content": EventFactory.create_event_content(response_content),
                "session_id": session_id
            },
            "session_id": session_id
        }

    @staticmethod
    def create_summarization_start_event(session_id: str, messages_count: int, tokens_before: int) -> dict:
        """Create event indicating summarization has started (collapsible header)."""
        from datetime import datetime, timezone
        return {
            "type": "summarization_start",
            "session_id": session_id,
            "metadata": {
                "messages_count": messages_count,
                "tokens_before": tokens_before,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        }

    @staticmethod
    def create_summarization_result_event(session_id: str, summary_content: str, tokens_after: int) -> dict:
        """Create event with summarization result (collapsible content)."""
        from datetime import datetime, timezone
        return {
            "type": "summarization_result",
            "session_id": session_id,
            "content": summary_content,
            "metadata": {
                "tokens_after": tokens_after,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        }





# =============================================================================
# EVENT HELPER FUNCTIONS
# =============================================================================

def check_extended_thinking_feedback(event: dict, state: Any, session_id: str, accumulated_content: str) -> str | None:
    """Check and create extended thinking feedback if needed."""
    if (not accumulated_content and
        not getattr(state, "extended_thinking_feedback_sent", True)):

        llm_instance = event.get("data", {}).get("llm_instance")
        if llm_instance:
            # Import here to avoid circular imports
            from .state_management import check_and_create_extended_thinking_feedback
            feedback_event = check_and_create_extended_thinking_feedback(llm_instance, session_id)
            if feedback_event:
                state.extended_thinking_feedback_sent = True
                return feedback_event
    return None


def check_api_failure(accumulated_content: str, session_id: str) -> str | None:
    """Check for Extended Thinking API failures and create notification."""
    if "Extended Thinking API is currently experiencing server issues" not in accumulated_content:
        return None

    logger.warning("🧠 Extended Thinking API failure detected")
    api_failure_message = (
        "⚠️ **Extended Thinking temporarily unavailable** - "
        "The advanced reasoning system is experiencing issues. "
        "Please try your request again with Extended Thinking disabled "
        "for faster response, or wait a few minutes and retry."
    )

    # Import here to avoid circular imports
    from app.utils.notification_utils import format_notification_event

    error_notification = format_notification_event(
        message=api_failure_message,
        notification_type="warning",
        session_id=session_id
    )
    return EventFactory.create_json_event(error_notification)


def validate_content_separation(content: str, is_thinking: bool, event_type: str) -> None:
    """
    Validate that thinking and response content are properly separated.

    Args:
        content: The content to validate
        is_thinking: Whether this is thinking content
        event_type: The event type being created (for logging)

    Raises:
        ValueError: If thinking tags are found in regular response content
    """
    if not content:
        return

    content_lower = content.lower()
    has_thinking_tags = "<thinking>" in content_lower or "</thinking>" in content_lower

    if is_thinking:
        # Thinking content should have tags already stripped
        if has_thinking_tags:
            logger.warning(f"🚨 VALIDATION WARNING: Thinking tags found in thinking content (event: {event_type})")
    elif has_thinking_tags:
        # Regular response content must NEVER contain thinking tags
        logger.error(f"🚨 SEPARATION ERROR: Thinking tags found in regular content (event: {event_type})")
        logger.error(f"Content preview: {content[:200]}")
        raise ValueError("Thinking tags must not appear in regular response content")


class StreamingUtils:
    """Utility class for streaming operations."""

    @staticmethod
    def log_client_disconnection(event_description: str, error: Exception) -> None:
        """Log client disconnection during event yield."""
        logger.info(f"Client disconnected during {event_description} yield: {error}")



class EventHandlers:
    """Class for handling different types of streaming events."""

    @staticmethod
    def handle_chat_model_stream(event: dict, session_id: str, state: Any | None = None) -> dict | None:
        """
        Handle streaming text from the model, detecting thinking blocks in real-time.

        Simplified flow:
        1. Detect <thinking> → emit thinking_start
        2. Stream chunks → emit thinking_chunk (with tags stripped)
        3. Detect </thinking> → emit thinking_end
        4. Process remaining content as regular response
        """
        chunk = event.get("data", {}).get("chunk")
        if not chunk:
            return None

        # Extract text content from ChatGenerationChunk
        text_content = None

        # Try to get content from chunk.message.content (ChatGenerationChunk)
        if hasattr(chunk, "message") and hasattr(chunk.message, "content"):
            text_content = chunk.message.content
        # Try direct .content attribute (fallback)
        elif hasattr(chunk, "content"):
            text_content = chunk.content

        if not text_content:
            return None

        text_content = _normalize_content(text_content)
        if not text_content:
            return None

        # 🔍 DEBUG: Log RAW chunk before any processing
        logger.debug(f"Chat model stream: content_len={len(text_content)}")

        # Initialize generic tag processing state if not present (lazy initialization fallback)
        if state is not None and not hasattr(state, "chunk_buffer"):
            state.pending_content = ""
            state.chunk_buffer = ""
            state.pending_end = None
            logger.error("🚨 CRITICAL: Lazy initialization triggered - state attributes were not initialized in __init__!")

        # === GENERIC TAG PROCESSOR ===
        # Works for ANY XML-style tags: <tag>content</tag>
        # Add new tags to TAG_CONFIG - simple and extensible!

        TAG_CONFIG = {
            "thinking": {"start": "thinking_start", "chunk": "thinking_chunk", "end": "thinking_end"}
            # Add more: 'analysis': {...}, 'code': {...}, etc.
        }

        if state is not None:
            # Check if we're processing pending content or new content
            if state.pending_content:
                content = state.pending_content
                state.pending_content = ""
                # Don't buffer pending content
            else:
                # Buffer new content
                state.chunk_buffer += text_content
                content = state.chunk_buffer

                # Check for partial tags (works for all configured tags)
                content_lower = content.lower()
                has_complete = any(f"<{tag}>" in content_lower or f"</{tag}>" in content_lower for tag in TAG_CONFIG)
                has_partial = any(content_lower.endswith(f"<{tag[:i]}") for tag in TAG_CONFIG for i in range(1, len(tag)+1))

                if has_partial and not has_complete:
                    return None  # Wait for complete tag

                # Clear buffer
                state.chunk_buffer = ""

            content_lower = content.lower()

            # Process each tag type
            for tag_name, events in TAG_CONFIG.items():
                start_tag = f"<{tag_name}>"
                end_tag = f"</{tag_name}>"
                flag = f"{tag_name}_active"

                if not hasattr(state, flag):
                    setattr(state, flag, False)

                is_active = getattr(state, flag)

                # Start tag detected
                if start_tag in content_lower and not is_active:
                    setattr(state, flag, True)
                    idx = content_lower.find(start_tag) + len(start_tag)
                    state.pending_content = content[idx:]
                    return {"type": events["start"], "session_id": session_id, "timestamp": time.time()}

                # End tag detected
                if end_tag in content_lower and is_active:
                    setattr(state, flag, False)
                    idx = content_lower.find(end_tag)
                    chunk = content[:idx]
                    state.pending_content = content[idx + len(end_tag):]

                    if chunk.strip():
                        state.pending_end = tag_name
                        return {"type": events["chunk"], "content": EventFactory.create_event_content(chunk), "session_id": session_id}
                    return {"type": events["end"], "session_id": session_id, "timestamp": time.time()}

                # Emit pending end
                if hasattr(state, "pending_end") and state.pending_end == tag_name:
                    state.pending_end = None
                    return {"type": events["end"], "session_id": session_id, "timestamp": time.time()}

                # Inside tag - emit chunk
                if is_active and content.strip():
                    return {"type": events["chunk"], "content": EventFactory.create_event_content(content), "session_id": session_id}

        # Regular content (outside tags)
        # Filter thinking tags (4a requirement)
        content = ContentProcessor.filter_thinking_tags(text_content, state)
        if not content:
            return None

        # DO NOT process S3 URLs during streaming chunks (they arrive fragmented)
        # S3 URL processing will happen at on_chat_model_end when complete response is available
        # During streaming, just pass through raw content as-is

        # Return immediately - no buffering (3b requirement)
        return EventFactory.create_agent_response_event(content, session_id)


    @staticmethod
    def handle_tool_call_thinking(output_data: Any, session_id: str, user_message_timestamp: float | None = None) -> dict | None:
        """Handle tool call with thinking blocks."""
        if not (hasattr(output_data, "additional_kwargs") and output_data.additional_kwargs.get("is_tool_call_with_thinking")):
            return None

        thinking_content = output_data.additional_kwargs.get("tool_call_thinking", "")
        if not thinking_content:
            return None

        logger.info(f"🔧 Processing tool call with thinking - thinking: {len(thinking_content)} chars, tool calls: {len(getattr(output_data, 'tool_calls', []))}")

        thinking_event = {
            "type": "thinking_block",
            "content": EventFactory.create_event_content(f"[THINKING_BLOCK]{thinking_content}[/THINKING_BLOCK]"),
            "session_id": session_id
        }

        # Calculate timestamp for thinking block
        if user_message_timestamp:
            thinking_event["timestamp"] = user_message_timestamp + THINKING_TIMESTAMP_OFFSET
        else:
            thinking_event["timestamp"] = time.time() - 1.0

        logger.info("🔧 Created tool call thinking block event - will be stored immediately during streaming")
        return thinking_event

    @staticmethod
    def handle_chat_model_end(event: dict, session_id: str, user_message_timestamp: float | None = None, state: Any | None = None) -> dict | None:
        """Handle structured output from models with structured response."""
        output_data = event.get("data", {}).get("output", {})
        raw_data = event.get("data", {})

        # Check for tool call thinking first
        tool_thinking_event = EventHandlers.handle_tool_call_thinking(output_data, session_id, user_message_timestamp)
        if tool_thinking_event:
            return tool_thinking_event

        # Check for thinking content in additional_kwargs (from unified single call)
        if hasattr(output_data, "additional_kwargs"):
            thinking_content = output_data.additional_kwargs.get("thinking_content")
            has_thinking = output_data.additional_kwargs.get("has_thinking_block", False)

            if thinking_content and has_thinking:
                logger.info(f"🧠 Found thinking content in additional_kwargs: {len(thinking_content)} chars")

                # Create thinking block event
                thinking_event = {
                    "type": "thinking_block",
                    "content": EventFactory.create_event_content(f"[THINKING_BLOCK]{thinking_content}[/THINKING_BLOCK]"),
                    "session_id": session_id
                }

                # Add timestamp
                if user_message_timestamp:
                    thinking_event["timestamp"] = user_message_timestamp + THINKING_TIMESTAMP_OFFSET
                else:
                    thinking_event["timestamp"] = time.time() - 1.0

                logger.info("🧠 Created thinking block event from additional_kwargs")
                return thinking_event

        # Try to retrieve structured output from cache
        structured_output = CacheManager.retrieve_structured_output_from_cache(event, output_data, raw_data)

        # Process structured output if found
        if structured_output and hasattr(structured_output, "thinking") and hasattr(structured_output, "response"):
            thinking_content = structured_output.thinking
            response_content = structured_output.response
            logger.info(f"🔧 Processing structured output from parsed field - thinking: {len(thinking_content)} chars, response: {len(response_content)} chars")
            logger.info("🗄️ SKIPPING: Thinking block storage during streaming (will be handled by final cleanup)")
            return EventFactory.create_structured_output_event(thinking_content, response_content, session_id)

        # Check for direct structured output (fallback)
        if hasattr(output_data, "thinking") and hasattr(output_data, "response"):
            thinking_content = output_data.thinking
            response_content = output_data.response

            if thinking_content and response_content:
                logger.info(f"🔧 Processing direct structured output - thinking: {len(thinking_content)} chars, response: {len(response_content)} chars")
                logger.info("🗄️ SKIPPING: Direct structured output storage during streaming (will be handled by final cleanup)")
                return EventFactory.create_structured_output_event(thinking_content, response_content, session_id)

        # Handle regular text response from non-streaming models (e.g., GeminiProvider)
        # BUT: Skip in streaming mode ONLY if chunks were already sent via on_chat_model_stream
        # For non-streaming models like Gemini, we need to send this response
        if hasattr(output_data, "content") and output_data.content:
            has_tool_calls = hasattr(output_data, "tool_calls") and output_data.tool_calls
            if not has_tool_calls:
                # For streaming mode, only skip if we got streaming chunks (check accumulated_content)
                # If accumulated_content is empty, chunks weren't sent, so we must send this response
                if state and getattr(state.request, "stream", True):
                    # Check if content was already streamed in real-time
                    if state.accumulated_content.strip():
                        return None
                    # else: No chunks were sent (Gemini doesn't stream), so send this response

                text_content = _normalize_content(output_data.content)

                # Create agent response event
                agent_response_event = {
                    "type": "agent_response",
                    "content": EventFactory.create_event_content(text_content),
                    "session_id": session_id
                }

                if user_message_timestamp:
                    agent_response_event["timestamp"] = user_message_timestamp
                else:
                    agent_response_event["timestamp"] = time.time()

                return agent_response_event

        # Handle tool calls without text content (intermediate response)
        if hasattr(output_data, "tool_calls") and output_data.tool_calls:
            # Tool calls will be handled by LangGraph event loop
            return None

        # No handler matched
        return None


def convert_langgraph_event_to_adk(event: dict, session_id: str, monitor: ToolCallMonitor, user_message_timestamp: float | None = None, state: Any | None = None) -> dict | None:
    """Convert LangGraph streaming event to ADK-compatible format."""
    event_type = event.get("event", "")
    event_name = event.get("name", "")
    logger.debug(f"🔍 DEBUG: Processing event type: {event_type}, name: {event_name}")

    # Skip events we don't want to forward
    if event_name in ["RunnableSequence", "RunnableLambda", "RunnablePassthrough"] or event_type in ["on_chain_start"]:
        return None

    # Delegate to specific event handlers using classes
    handlers = {
        "on_chat_model_stream": lambda: EventHandlers.handle_chat_model_stream(event, session_id, state),
        "on_tool_start": lambda: ToolEventHandlers.handle_tool_start(event, session_id, monitor),
        "on_chat_model_end": lambda: EventHandlers.handle_chat_model_end(event, session_id, user_message_timestamp, state),
        "on_tool_end": lambda: ToolEventHandlers.handle_tool_end(event, session_id, monitor)
    }

    handler = handlers.get(event_type)
    return handler() if handler else None


class EventProcessor:
    """Streamlined event processing for streaming events."""

    @staticmethod
    async def process_streaming_event(
        event: dict,
        state: Any,  # EventStreamState - avoiding circular import
        thinking_analyzer: Any  # StreamingThinkingAnalyzer - avoiding circular import
    ) -> tuple[str | None, str, bool]:
        """Process a single streaming event and return response if needed."""
        event_type = event.get("event", "")

        # Track model start events to count calls
        if event_type == "on_chat_model_start":
            state.model_call_count += 1
            state.current_response_start_pos = len(state.accumulated_content)
            logger.info(f"🔢 MODEL CALL #{state.model_call_count} started (tracking from position {state.current_response_start_pos})")
            return None, state.accumulated_content, False

        # ✅ Handle streaming chunks from the model
        if event_type == "on_chat_model_stream":
            chunk = event.get("data", {}).get("chunk", {})
            chunk_content = ""
            if hasattr(chunk, "content") and chunk.content:
                chunk_content = _normalize_content(chunk.content)

            # Detect if this is the structured output call (contains JSON)
            if chunk_content:
                # Detect structured output by JSON format (commented out - we disabled structured output)
                if chunk_content.strip().startswith(('{"', '{"thinking')):
                    state.in_structured_output_call = True
                    logger.info(f"🎯 DETECTED STRUCTURED OUTPUT CALL (call #{state.model_call_count}) - will NOT stream")

            # Stream ALL natural language responses (skip only structured output JSON)
            if not state.in_structured_output_call:
                streaming_event = EventHandlers.handle_chat_model_stream(event, state.thread_id, state)
                if streaming_event:
                    logger.info(f"[STREAMING] EventHandlers.handle_chat_model_stream returned event of type: {streaming_event.get('type')}")
                    # Check event type to determine if we should accumulate content
                    event_type = streaming_event.get("type")

                    # Thinking-related events should NOT be added to accumulated_content
                    if event_type in ("thinking_start", "thinking_chunk", "thinking_end", "thinking_block"):
                        logger.info(f"🧠 {event_type} event detected, not adding to accumulated_content")
                        # Return thinking event but don't update accumulated content
                        return EventFactory.create_json_event(streaming_event), state.accumulated_content, False

                    # Accumulate content (only for regular responses, not thinking)
                    content_parts = streaming_event.get("content", {}).get("parts", [])
                    for part in content_parts:
                        if "text" in part:
                            state.accumulated_content += part["text"]

                    logger.info(f"[STREAMING] Sending streaming chunk to frontend, accumulated_content length now: {len(state.accumulated_content)}")
                    # Return the streaming chunk to be sent to frontend immediately
                    return EventFactory.create_json_event(streaming_event), state.accumulated_content, False
            else:
                logger.info(f"⏭️  SKIP streaming for structured output call #{state.model_call_count}")

            return None, state.accumulated_content, False

        # Track model end events
        if event_type == "on_chat_model_end":
            state.model_end_count += 1
            logger.info(f"🏁 MODEL CALL #{state.model_end_count} completed (in_structured_output_call: {state.in_structured_output_call})")

            # Capture actual API token usage from the completed model output so the next
            # DB write (assistant text or tool_call) can persist it on the row that owns
            # this API call. Providers that don't report usage leave this as None, which
            # causes the storage layer to fall back to estimation.
            from app.llm.router import ModelRouter
            output_msg = event.get("data", {}).get("output")
            state.last_api_token_usage = ModelRouter.normalize_response(output_msg, state.model_name) if output_msg is not None else None
            if state.last_api_token_usage:
                logger.info(f"📊 Captured API token usage: {state.last_api_token_usage}")
                # Cache input/output separately so they survive DB-write consumption and
                # can be exposed via the token_count streaming event. Together they
                # represent the true context-window state (input = prompt seen by this
                # call, output = response that's now in context for the next call).
                input_t = state.last_api_token_usage.get("input_tokens")
                output_t = state.last_api_token_usage.get("output_tokens")
                if input_t:
                    state.latest_actual_input_tokens = input_t
                if output_t:
                    state.latest_actual_output_tokens = output_t

            # Store the response that was accumulated during this model call
            if not state.in_structured_output_call:
                current_response = state.accumulated_content[state.current_response_start_pos:]
                if current_response.strip():
                    from .storage import StorageManager
                    # Process S3 URLs in the complete accumulated response BEFORE storing
                    from app.utils.input_parser_utils import process_plot_text
                    processed_response = process_plot_text(current_response)

                    token_count_event = await StorageManager.store_response_immediately(state, processed_response, "assistant")
                    logger.info(f"🔧 Stored model response to database: {len(processed_response)} chars")
                    # Send token count event immediately after storing
                    if token_count_event:
                        return token_count_event, state.accumulated_content, False
                else:
                    logger.debug(f"No new content to store (accumulated: {len(state.accumulated_content)}, start_pos: {state.current_response_start_pos})")

        # Emit corrected token count only when compaction actually reduced tokens
        if event_type == "on_chain_end" and event.get("name") == "compact":
            compacted_messages = event.get("data", {}).get("output", {}).get("messages", [])
            if compacted_messages:
                from .storage import StorageManager
                token_count_event = StorageManager.create_token_count_update_event(state)
                if token_count_event:
                    logger.info("📊 Emitting post-compaction token count correction for session %s", state.thread_id)
                    return token_count_event, state.accumulated_content, False

        adk_event = convert_langgraph_event_to_adk(
            event, state.thread_id, state.monitor, state.user_message_timestamp, state
        )

        if "tool" in event_type:
            logger.warning(f"🔄 EVENT: {event_type} - Monitor count: {state.monitor.total_tool_calls}")

        if not adk_event:
            return None, state.accumulated_content, False

        return await EventProcessor._handle_adk_event(adk_event, event, state)

    @staticmethod
    async def _handle_adk_event(adk_event: dict, event: dict, state: Any) -> tuple[str | None, str, bool]:
        """Handle ADK event based on its type."""
        event_type = adk_event.get("type")
        handlers = {
            "structured_output": lambda: StructuredOutputProcessor.handle_structured_output(adk_event, event, state, state.accumulated_content),
            "thinking_block": lambda: ResponseEventProcessor.handle_thinking_block_event(adk_event, state, state.accumulated_content),
            "agent_response": lambda: ResponseEventProcessor.handle_agent_response_event(adk_event, state, state.accumulated_content)
        }

        if event_type in handlers:
            return await handlers[event_type]()

        if event_type in ["tool_call", "tool_response"]:
            return await EventProcessor._handle_tool_event(adk_event, state)

        return EventFactory.create_json_event(adk_event), state.accumulated_content, False

    @staticmethod
    async def _handle_tool_event(adk_event: dict, state: Any) -> tuple[str | None, str, bool]:
        """Handle tool call and response events."""
        # Import here to avoid circular imports
        from .storage import StorageManager

        state.tool_call_events.append(adk_event)

        event_type = adk_event.get("type")

        # ALWAYS send tool_call events immediately (user should see what tool is being called)
        if event_type == "tool_call":
            logger.info(f"🔧 Sending tool_call event immediately: {adk_event.get('content', {}).get('parts', [{}])[0].get('function_call', {}).get('name', 'unknown')}")

            token_count_event = None
            if state and state.immediate_storage_enabled:
                token_count_event = await StorageManager.store_tool_event_immediately(state, adk_event)

            tool_event_json = EventFactory.create_json_event(adk_event)
            # Append token count update if available
            if token_count_event:
                tool_event_json += token_count_event
            return tool_event_json, state.accumulated_content, False

        # For tool_response, check if it's from a visualization tool
        if event_type == "tool_response":
            from app.utils.s3_utils import process_s3_urls_in_text

            tile_id = getattr(state.request, "agent_type", None) if state else None
            try:
                parts = adk_event.get("content", {}).get("parts", [])
                for part in parts:
                    if "function_response" in part:
                        func_response = part["function_response"]
                        response_data = func_response.get("response", {})
                        if "result" in response_data:
                            processed_result = process_s3_urls_in_text(str(response_data["result"]), tile_id=tile_id)
                            response_data["result"] = processed_result
            except Exception as e:
                logger.warning("Error processing S3 URLs in tool_response: %s", e)

            # Store processed tool event to database
            token_count_event = None
            if state and state.immediate_storage_enabled:
                token_count_event = await StorageManager.store_tool_event_immediately(state, adk_event)

            # Send tool response immediately
            tool_response_json = EventFactory.create_json_event(adk_event)
            if token_count_event:
                tool_response_json += token_count_event
            return tool_response_json, state.accumulated_content, False

        # For non-response tool events
        token_count_event = None
        if state and state.immediate_storage_enabled:
            token_count_event = await StorageManager.store_tool_event_immediately(state, adk_event)

        tool_response_json = EventFactory.create_json_event(adk_event)
        if token_count_event:
            tool_response_json += token_count_event
        return tool_response_json, state.accumulated_content, False


class ResponseEventProcessor:
    """Handles response event processing and event creation for different event types."""

    @staticmethod
    async def handle_agent_response_event(adk_event: dict, state: Any, accumulated_content: str) -> tuple[str | None, str, bool]:
        """Handle agent response events."""
        content_parts = adk_event.get("content", {}).get("parts", [])
        response_text = ""
        for part in content_parts:
            if "text" in part:
                text = part["text"]
                accumulated_content += text
                response_text += text

        # Store agent response immediately
        token_count_event = None
        if state and state.immediate_storage_enabled and response_text.strip():
            token_count_event = await StorageManager.store_response_immediately(state, response_text, "assistant")

        # Send agent response immediately
        response_json = EventFactory.create_json_event(adk_event)
        # Append token count update if available
        if token_count_event:
            response_json += token_count_event
        return response_json, accumulated_content, False

    @staticmethod
    async def handle_thinking_block_event(adk_event: dict, state: Any, accumulated_content: str) -> tuple[str, str, bool]:
        """Handle thinking block events for non-extended thinking."""
        # Import here to avoid circular imports
        from .thinking import ThinkingProcessor

        ThinkingProcessor.process_thinking_block_content(adk_event, state)
        return EventFactory.create_json_event(adk_event), accumulated_content, False

    @staticmethod
    async def _process_s3_urls_in_event(adk_event: dict) -> dict:
        """Process S3 URLs in agent response event to convert them to proxy URLs."""
        from app.utils.input_parser_utils import process_plot_text

        try:
            content_parts = adk_event.get("content", {}).get("parts", [])
            if not content_parts:
                return adk_event

            # Process text in each part to convert S3 URLs to proxy URLs
            modified = False
            for part in content_parts:
                if "text" in part:
                    original_text = part["text"]
                    processed_text = process_plot_text(original_text)
                    if processed_text != original_text:
                        part["text"] = processed_text
                        modified = True
                        logger.info("🎨 Processed S3 URLs in agent response (converted direct S3 to proxy URLs)")

            return adk_event
        except Exception as e:
            logger.warning("🎨 Error processing S3 URLs in event: %s", e)
            return adk_event

    @staticmethod
    async def _process_s3_urls_in_tool_response(adk_event: dict) -> dict:
        """Process S3 URLs in tool response event to convert them to proxy URLs."""
        from app.utils.input_parser_utils import process_plot_text

        try:
            content_parts = adk_event.get("content", {}).get("parts", [])
            if not content_parts:
                return adk_event

            # Process S3 URLs in tool response result field
            for part in content_parts:
                if "function_response" in part:
                    func_response = part["function_response"]
                    response_data = func_response.get("response", {})
                    if "result" in response_data:
                        original_result = response_data["result"]
                        processed_result = process_plot_text(str(original_result))
                        if processed_result != original_result:
                            response_data["result"] = processed_result
                            logger.info("🎨 Processed S3 URLs in tool response result")

            return adk_event
        except Exception as e:
            logger.warning("🎨 Error processing S3 URLs in tool response: %s", e)
            return adk_event


    @staticmethod
    def calculate_token_breakdown(state: Any, cumulative_token_count: int = None) -> tuple[int, int, int]:
        """
        Calculate token overhead breakdown into system and tools components.

        Fallback estimation for cached agents:
        - Overhead estimated as 30% of cumulative tokens (tuned for analytics agents)
        - Split assumed as 85% system prompt, 15% tools (typical distribution)
        - These estimates are used when agent state doesn't contain system_prompt/tools

        Returns:
            tuple[overhead_tokens, system_tokens, tools_tokens]
        """
        overhead_tokens = None
        system_tokens = None
        tools_tokens = None

        # Calculate overhead tokens (system prompt + tools) separately
        if state.system_prompt or state.tools:
            from app.utils.token_counter import TokenCounter

            # Calculate system prompt tokens separately
            system_tokens = TokenCounter.count_tokens_for_model(
                messages=[],
                model_name=state.model_name,
                system_prompt=state.system_prompt,
                tools=None
            ) if state.system_prompt else 0

            # Calculate tools tokens separately
            tools_tokens = TokenCounter.count_tokens_for_model(
                messages=[],
                model_name=state.model_name,
                system_prompt=None,
                tools=state.tools
            ) if state.tools else 0

            overhead_tokens = system_tokens + tools_tokens

            logger.info(
                f"📊 Token Overhead Breakdown - "
                f"System: {system_tokens:,} tokens ({len(state.system_prompt) if state.system_prompt else 0:,} chars), "
                f"Tools: {tools_tokens:,} tokens ({len(state.tools) if state.tools else 0} tools), "
                f"Total Overhead: {overhead_tokens:,}"
            )

        # Fallback estimation: If overhead exists but breakdown doesn't, estimate the split
        if overhead_tokens and overhead_tokens > 0:
            if system_tokens is None or tools_tokens is None:
                # Estimate: typical split is ~85% system prompt, ~15% tools
                system_tokens = int(overhead_tokens * 0.85)
                tools_tokens = overhead_tokens - system_tokens
                logger.debug("📊 Estimated token breakdown - System: ~%s, Tools: ~%s",
                           f"{system_tokens:,}", f"{tools_tokens:,}")
        elif cumulative_token_count and cumulative_token_count > 0:
            # No overhead calculated at all (cached agent with None prompt/tools)
            # Estimate overhead as 30% of cumulative (typical for analytics agents)
            overhead_tokens = int(cumulative_token_count * 0.3)
            system_tokens = int(overhead_tokens * 0.85)
            tools_tokens = overhead_tokens - system_tokens
            logger.debug("📊 Estimated full overhead (cached agent) - Overhead: ~%s, System: ~%s, Tools: ~%s",
                       f"{overhead_tokens:,}", f"{system_tokens:,}", f"{tools_tokens:,}")

        return overhead_tokens, system_tokens, tools_tokens

    @staticmethod
    def create_fallback_response(accumulated_content: str, state: Any) -> str:
        """Create fallback response for error cases."""
        # Import here to avoid circular imports
        from app.utils.notification_utils import create_error_feedback_message

        from .constants import StreamingConfig

        if accumulated_content.strip():
            fallback_response = accumulated_content
        else:
            fallback_message, _ = create_error_feedback_message("model_error", StreamingConfig.MESSAGES["processing_error"])
            fallback_response = fallback_message

        # Get token count from state
        token_count = getattr(state, "current_response_token_count", None)

        # Get cumulative token count from database (with system overhead)
        cumulative_token_count = None
        overhead_tokens = None
        system_tokens = None
        tools_tokens = None
        summarization_count = None

        try:
            from app.storage.conversation_service import ConversationService
            cumulative_token_count = ConversationService.calculate_total_context_tokens(
                session_id=state.thread_id,
                model_name=state.model_name,
                system_prompt=state.system_prompt,
                tools=state.tools
            )

            # Calculate token breakdown using helper method
            overhead_tokens, system_tokens, tools_tokens = ResponseEventProcessor.calculate_token_breakdown(
                state, cumulative_token_count
            )

            # Get summarization count using existing helper
            summarization_count = ConversationService.get_summarization_count(state.thread_id)

        except Exception as e:
            logger.warning(f"Failed to get token metadata: {e}")

        final_event = EventFactory.create_final_response_event(
            fallback_response, state.thread_id, token_count, cumulative_token_count,
            summarization_count, system_tokens, tools_tokens
        )
        state.final_response_processed = True
        return EventFactory.create_json_event(final_event)

    @staticmethod
    def log_extracted_thinking(extracted_thinking: str) -> None:
        """Log extracted thinking information."""
        if extracted_thinking:
            logger.info(f"Extracted thinking content: {len(extracted_thinking)} characters")

    @classmethod
    def determine_final_response_strategy(cls, accumulated_content: str, final_response: str, state: Any) -> dict:
        """Determine the appropriate final response strategy."""
        # Get token count from state
        token_count = getattr(state, "current_response_token_count", None)

        # Get cumulative token count from database (with system overhead)
        cumulative_token_count = None
        overhead_tokens = None
        system_tokens = None
        tools_tokens = None
        summarization_count = None

        try:
            from app.storage.conversation_service import ConversationService
            cumulative_token_count = ConversationService.calculate_total_context_tokens(
                session_id=state.thread_id,
                model_name=state.model_name,
                system_prompt=state.system_prompt,
                tools=state.tools
            )

            # Calculate token breakdown using helper method
            overhead_tokens, system_tokens, tools_tokens = ResponseEventProcessor.calculate_token_breakdown(
                state, cumulative_token_count
            )

            # Get summarization count using existing helper
            summarization_count = ConversationService.get_summarization_count(state.thread_id)

        except Exception as e:
            logger.warning(f"Failed to get token metadata: {e}")

        logger.debug("🔍 DEBUG TOKEN CALC - overhead: %s, system: %s, tools: %s, cumulative: %s",
                    overhead_tokens, system_tokens, tools_tokens, cumulative_token_count)

        # Fallback: If overhead exists but breakdown doesn't, estimate the split
        # OR if overhead is None but cumulative exists, estimate everything
        if overhead_tokens and overhead_tokens > 0:
            if system_tokens is None or tools_tokens is None:
                # Estimate: typical split is ~85% system prompt, ~15% tools
                system_tokens = int(overhead_tokens * 0.85)
                tools_tokens = overhead_tokens - system_tokens
                logger.debug("📊 Estimated token breakdown - System: ~%s, Tools: ~%s",
                           f"{system_tokens:,}", f"{tools_tokens:,}")
        elif cumulative_token_count and cumulative_token_count > 0:
            # No overhead calculated at all (cached agent with None prompt/tools)
            # Estimate overhead as 30% of cumulative (typical for analytics agents)
            overhead_tokens = int(cumulative_token_count * 0.3)
            system_tokens = int(overhead_tokens * 0.85)
            tools_tokens = overhead_tokens - system_tokens
            logger.debug("📊 Estimated full overhead (cached agent) - Overhead: ~%s, System: ~%s, Tools: ~%s",
                       f"{overhead_tokens:,}", f"{system_tokens:,}", f"{tools_tokens:,}")

        if not accumulated_content.strip():
            # Empty content during streaming - send the processed response (fallback)
            return EventFactory.create_final_response_event(
                final_response, state.thread_id, token_count, cumulative_token_count,
                summarization_count, system_tokens, tools_tokens
            )

        # Import here to avoid circular imports
        from .content_processing import ContentProcessor
        if ContentProcessor.has_processed_s3_content(final_response, accumulated_content):
            # S3 URLs were processed and converted to HTML - send processed version
            logger.info("🎨 Sending processed final response with converted S3 URLs (tokens: %s)", token_count)
            return EventFactory.create_final_response_event(
                final_response, state.thread_id, token_count, cumulative_token_count,
                summarization_count, system_tokens, tools_tokens
            )

        # Check if content was normalized (GPT-5 markdown fixes)
        # If the final_response differs from accumulated_content, send the corrected version
        if final_response.strip() != accumulated_content.strip():
            logger.info("🔧 Content was normalized (GPT-5 markdown fix) - sending corrected final response (tokens: %s)", token_count)
            return EventFactory.create_final_response_event(
                final_response, state.thread_id, token_count, cumulative_token_count,
                summarization_count, system_tokens, tools_tokens
            )

        # Content was already streamed and no processing needed - send empty final event
        logger.info("📤 Content already streamed - sending empty final event to signal completion (tokens: %s)", token_count)
        return EventFactory.create_final_response_event(
            "", state.thread_id, token_count, cumulative_token_count,
            summarization_count, system_tokens, tools_tokens
        )



class ThinkingEventProcessor:
    """Handles thinking event creation and processing."""

    @staticmethod
    def handle_thinking_stream_sync(content: str, thinking_analyzer: Any, session_id: str) -> str | None:
        """Handle thinking content in synchronous streaming with native format."""
        if not (content and content.strip()):
            return None

        thinking_event = {
            "type": "thinking_stream",
            "content": content.strip(),
            "session_id": session_id,
            "timestamp": time.time()
        }

        thinking_analyzer.thinking_streamed = True
        return EventFactory.create_json_event(thinking_event)


class FinalResponseProcessor:
    """Handles final response processing and event creation."""

    @staticmethod
    async def handle_final_response_processing(state: Any, accumulated_content: str) -> str:
        """Process and yield the final response event."""
        try:
            # Local import to avoid circular dependency
            from app.agents.conversation_flow import process_final_response

            final_response, extracted_thinking = await process_final_response(
                accumulated_content, state.request, thinking_streamed_in_realtime=state.thinking_streamed_in_realtime
            )

            ResponseEventProcessor.log_extracted_thinking(extracted_thinking)
            # Import here to avoid circular imports
            from .content_processing import ContentProcessor
            ContentProcessor.log_s3_debug_info(accumulated_content, final_response)

            # Handle S3 safety net processing
            if safety_event := ContentProcessor.handle_s3_safety_net(accumulated_content, state):
                return safety_event

            # Determine final response strategy
            final_event = ResponseEventProcessor.determine_final_response_strategy(accumulated_content, final_response, state)
            state.final_response_processed = True

            return EventFactory.create_json_event(final_event)

        except Exception as e:
            logger.error(f"Error processing final response: {e}")
            return ResponseEventProcessor.create_fallback_response(accumulated_content, state)


class StructuredOutputProcessor:
    """Handles structured output processing for thinking block + response events."""

    @staticmethod
    async def handle_structured_output(adk_event: dict, event: dict, state, accumulated_content: str) -> tuple[str, str, bool]:
        """Handle structured output events (thinking block + response)."""
        # Import here to avoid circular imports
        from .thinking import process_structured_thinking_content

        thinking_block = adk_event.get("thinking_block", {})
        response = adk_event.get("response", {})

        # Process thinking content
        await process_structured_thinking_content(thinking_block, event, state)

        # Store response content and update accumulated content
        accumulated_content = await StructuredOutputProcessor._process_structured_response_content(response, state, accumulated_content)

        # Build and return combined response
        return await StructuredOutputProcessor._build_structured_response(thinking_block, response, state, accumulated_content)

    @staticmethod
    async def _process_structured_response_content(response: dict, state, accumulated_content: str) -> str:
        """Process and store response content from structured output."""
        response_parts = response.get("content", {}).get("parts", [])

        for part in response_parts:
            if "text" not in part:
                continue

            text_content = part["text"]

            if text_content.strip() and state:
                # Import here to avoid circular imports
                from .storage import StorageManager
                # Note: Token count event is returned but we don't need to send it here
                # since structured output sends everything at once in _build_structured_response
                await StorageManager.store_response_immediately(state, text_content, "assistant")

            accumulated_content += text_content

        return accumulated_content

    @staticmethod
    async def _build_structured_response(thinking_block: dict, response: dict, state, accumulated_content: str) -> tuple[str, str, bool]:
        """Build combined structured response."""
        # Send thinking block first
        combined_json = EventFactory.create_json_event(thinking_block)

        # Send response event - it was NOT streamed chunk by chunk when in_structured_output_call=True
        response_event = StructuredOutputProcessor._get_response_event_for_structured_output(response, state)
        combined_json += f"\n{EventFactory.create_json_event(response_event)}"

        return combined_json, accumulated_content, False

    @staticmethod
    def _get_response_event_for_structured_output(response: dict, state) -> dict:
        """Get response event for structured output."""
        return response


class StreamProcessor:
    """Handles stream processing and event management."""

    @staticmethod
    async def process_stream_events(stream: Any, state: Any, thinking_analyzer: Any, event_count: int) -> AsyncGenerator[str, None]:
        """Process individual stream events."""
        logger.info(f"🔍 TRACE: Starting async for loop over agent stream for session {state.thread_id}")

        async for event in stream:
            event_count += 1
            try:
                event_json = await StreamProcessor.process_single_event(event, event_count, state, thinking_analyzer)
                if event_json:
                    async for json_chunk in StreamProcessor.yield_event_json(event_json, state.thread_id):
                        yield json_chunk
            except StopAsyncIteration:
                return
            except Exception as event_error:
                logger.error(f"Error processing event: {event_error}")
                continue

        logger.info(f"🔍 TRACE: Stream completed after {event_count} events for session {state.thread_id}")

    @classmethod
    async def finalize_stream_processing(cls, state: Any) -> None:
        """Finalize stream processing by resetting state."""
        # Reset visualization state
        if state:
            cls.reset_visualization_state(state)

    @staticmethod
    def reset_visualization_state(state: Any) -> None:
        """Reset visualization state."""
        state.in_visualization_flow = False
        state.visualization_content_buffer = ""
        state.visualization_content_sent = False

    @staticmethod
    def log_cancellation_error(thread_id: str, event_count: int) -> None:
        """Log cancellation error details."""
        logger.error("=" * 80)
        logger.error(f"🚨 STREAM PROCESSING CANCELLATION for session {thread_id}")
        logger.error(f"🚨 Events processed before cancellation: {event_count}")
        logger.error(traceback.format_exc())
        logger.error("=" * 80)

    @staticmethod
    async def process_single_event(event: dict, event_count: int, state: Any, thinking_analyzer: Any) -> str | None:
        """Process a single event and return JSON if needed."""
        # Import here to avoid circular imports
        from .tool_management import check_and_yield_timeouts

        logger.debug(f"🔍 TRACE: Processing event #{event_count} for session {state.thread_id}: {event.get('event', 'unknown')}")

        # Check for timeouts
        timeout_events = await check_and_yield_timeouts(state.monitor, state.conversation_start, state)
        for timeout_event, is_final in timeout_events:
            state.timeout_occurred = True
            state.timeout_reason = timeout_event.get("message", "Request timed out")

            # Critical: If tool call limit reached, stop the stream
            if is_final and state.tool_call_limit_reached:
                logger.warning("🔄 CRITICAL: Tool call limit reached - forcing stream termination")
                raise StopAsyncIteration

            return EventFactory.create_json_event(timeout_event)

        # Process the event
        try:
            # process_streaming_event is available locally in EventProcessor
            event_json, state.accumulated_content, is_thinking = await EventProcessor.process_streaming_event(
                event, state, thinking_analyzer
            )
            return event_json
        except Exception as event_processing_error:
            logger.error("=" * 80)
            logger.error(f"🚨 EVENT PROCESSING ERROR for session {state.thread_id}")
            logger.error(f"🚨 Error type: {type(event_processing_error).__name__}")
            logger.error(f"🚨 Error message: {event_processing_error!s}")
            logger.error(f"🚨 Event type: {event.get('event', 'unknown')}")
            logger.error(f"🚨 Event name: {event.get('name', 'unknown')}")
            logger.error("🚨 Error stack trace:")
            logger.error(traceback.format_exc())
            logger.error("=" * 80)
            raise

    @staticmethod
    async def yield_event_json(event_json: str, session_id: str) -> AsyncGenerator[str, None]:
        """Yield event JSON, handling multiple events in one response."""
        if "\n" in event_json and event_json.startswith('{"type":'):
            # Multiple events separated by newlines
            for single_event in event_json.split("\n"):
                if single_event.strip():
                    yield single_event + "\n"
        else:
            yield event_json + "\n"

    @staticmethod
    async def _handle_stream_error(stream_error: Exception, state: Any) -> AsyncGenerator[str, None]:
        """Handle stream errors and yield appropriate error events."""
        # Import here to avoid circular imports
        from app.utils.notification_utils import (
            create_error_feedback_message,
            format_notification_event,
        )

        from .errors import (
            ErrorHandler,
            create_unsupported_tools_error_event,
            is_unsupported_tool_error,
        )

        if is_unsupported_tool_error(stream_error):
            error_event = create_unsupported_tools_error_event()
            yield EventFactory.create_json_event(error_event)
            return

        # Determine error type and handle accordingly
        error_type = ErrorHandler._determine_error_type(str(stream_error), state)

        # Handle special cases
        if error_type.startswith("recursion_limit") and "with_summary" in error_type:
            async for summary_event in ErrorHandler._generate_recursion_summary(state):
                yield summary_event

        # Create and yield error notification
        user_message, notification_type = create_error_feedback_message(error_type, str(stream_error))
        error_notification = format_notification_event(
            message=user_message,
            notification_type=notification_type,
            session_id=getattr(state, "thread_id", ""),
            error_type=error_type,
            error_detail=str(stream_error),
        )
        yield EventFactory.create_json_event(error_notification)

        # Import here to avoid circular imports
        from .storage import ErrorStorageManager
        user_id = getattr(state.request, "user_id", "") if hasattr(state, "request") else ""
        await ErrorStorageManager.store_notification_if_needed(state, error_type, user_message, user_id)

    @staticmethod
    async def handle_main_streaming_loop(agent_stream: Any, state: Any) -> AsyncGenerator[str, None]:
        """Handle the main streaming loop with the agent."""
        # Import here to avoid circular imports
        from .thinking import StreamingThinkingAnalyzer

        logger.info(f"🔍 TRACE: Creating StreamingThinkingAnalyzer for session {state.thread_id}")
        thinking_analyzer = StreamingThinkingAnalyzer(
            state.thread_id,
            enable_extended_thinking=getattr(state.request, "enable_extended_thinking", False)
        )
        logger.info(f"🔍 TRACE: StreamingThinkingAnalyzer created, starting handle_stream_errors for session {state.thread_id}")

        event_counter = 0
        try:
            async for event_json in StreamProcessor.handle_stream_errors(agent_stream, state, thinking_analyzer):
                event_counter += 1
                logger.debug(f"🔍 TRACE: Yielding event #{event_counter} from handle_stream_errors for session {state.thread_id}")
                yield event_json
            logger.info(f"🔍 TRACE: handle_stream_errors completed successfully for session {state.thread_id}, total events: {event_counter}")
        except Exception as stream_err:
            logger.error(f"Stream loop error: {stream_err}", exc_info=True)
            raise
        except asyncio.CancelledError:
            logger.error("=" * 80)
            logger.error(f"🚨 HANDLE_STREAM_ERRORS CANCELLATION for session {state.thread_id}")
            logger.error("🚨 The cancellation is happening within handle_stream_errors function")
            logger.error("🚨 Stack trace at cancellation:")
            logger.error(traceback.format_exc())
            logger.error("=" * 80)
            raise

    @staticmethod
    async def handle_stream_errors(stream, state, thinking_analyzer=None) -> AsyncGenerator[str, None]:
        """Handle stream processing with error management."""
        # Import here to avoid circular imports
        from .thinking import StreamingThinkingAnalyzer

        thinking_analyzer = thinking_analyzer or StreamingThinkingAnalyzer(state.thread_id)
        event_count = 0

        try:
            async for processed_event in StreamProcessor.process_stream_events(stream, state, thinking_analyzer, event_count):
                yield processed_event

            await StreamProcessor.finalize_stream_processing(state)

        except asyncio.CancelledError:
            StreamProcessor.log_cancellation_error(state.thread_id, event_count)
            raise
        except Exception as stream_error:
            logger.error(f"Stream processing error: {stream_error}")
            async for error_event in StreamProcessor._handle_stream_error(stream_error, state):
                yield error_event


class SessionLogger:
    """Handles specialized logging operations for agent sessions."""

    @staticmethod
    def log_session_start(request: Any) -> None:  # ADKAgentChatRequest - avoiding circular import
        """Log session start information."""
        logger.info("=" * 50)
        logger.info("Starting chat session %s", request.session_id)
        logger.info("Agent: %s, Provider: %s, Temp: %s",
                   request.agent_type, request.llm_provider, request.temperature)
        logger.info("Input length: %d chars", len(request.user_input))
        logger.info("=" * 50)

    @staticmethod
    def log_cancellation_details(thread_id: str, state: Any, error_type: str = "CANCELLATION") -> None:  # EventStreamState - avoiding circular import
        """Log detailed cancellation information."""
        current_time = time.time()
        elapsed_time = current_time - state.conversation_start if hasattr(state, "conversation_start") else 0

        logger.error("=" * 60)
        logger.error("%s ANALYSIS for session %s", error_type, thread_id)
        logger.error("Occurred at: %.2fs into conversation", elapsed_time)
        logger.error("Accumulated content: %d chars",
                    len(state.accumulated_content) if hasattr(state, "accumulated_content") else 0)
        logger.error("Tool call events: %d",
                    len(state.tool_call_events) if hasattr(state, "tool_call_events") else 0)
        logger.error("Conversation stored: %s", getattr(state, "conversation_stored", False))
        logger.error("Final response processed: %s", getattr(state, "final_response_processed", False))
        logger.error("Stack trace:\n%s", traceback.format_exc())
        logger.error("=" * 60)


# Backward compatibility wrapper functions for orchestration.py migration
async def process_streaming_event(event: dict, state: Any, thinking_analyzer: Any) -> tuple[str | None, str, bool]:
    """
    Backward compatibility wrapper for process_streaming_event.

    This function has been moved to events.py as part of the EventProcessor class
    for better organization of event handling logic.
    """
    # Import here to avoid circular imports - though this import is within the same file now
    return await EventProcessor.process_streaming_event(event, state, thinking_analyzer)


