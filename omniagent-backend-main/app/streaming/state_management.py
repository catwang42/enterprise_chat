"""
Unified state and flow management for streaming operations.

This module consolidates all state-related functionality including:
- Core streaming state management (EventStreamState)
- Conversation cancellation and timeout handling
- State initialization, cleanup, and reset utilities
- Flow control and state transitions
"""

import asyncio
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import HumanMessage, get_buffer_string
from langchain_core.messages.utils import convert_to_messages

# Import dependencies
from app.core.config import logger  # Use custom logger from app config
from app.utils.conversation_utils import (
    load_conversation_state,
    store_conversation_messages,
)
from app.utils.notification_utils import (
    create_user_friendly_fallback_message,
    format_notification_event,
)

from .constants import StreamingConfig
from .tool_management import ToolCallMonitor


# SECTION 1: Core State Classes (MOVED FROM core.py)
class EventStreamState:
    """Data class to hold event stream state variables."""

    def __init__(self, thread_id: str, request: Any, user_content: Any):
        self.thread_id = thread_id
        self.request = request
        self.user_content = user_content
        self.monitor = ToolCallMonitor()
        self.conversation_start = time.time()
        self.current_task = asyncio.current_task()
        self.user_message_timestamp = self.conversation_start
        self.tools_used = []
        self.user_messages = [request.user_input]
        self.agent_responses = []
        self.conversation_stored = False
        self.thinking_streamed_in_realtime = False
        self.accumulated_content = ""
        self.tool_call_events = []
        self.extracted_thinking_content = None  # Store thinking content from structured output (legacy)
        self.extracted_thinking_blocks = []    # Store multiple thinking blocks separately

        # 🔧 TOKEN COUNTING CONTEXT: Store system prompt and tools for accurate token calculation
        self.model_name = None  # Model name for token counting
        self.system_prompt = None  # System prompt sent with each request
        self.tools = None  # Tool definitions sent with each request
        self.agent_config = None  # Agent configuration for provider/model routing

        # 🔧 ROBUST SOLUTION: Track individual responses as they're stored
        self.stored_responses = []  # List of responses already stored to database
        self.response_counter = 0   # Counter for response timestamp sequencing
        self.tool_counter = 0       # Counter for tool event timestamp sequencing
        self.overall_counter = 0    # Overall counter for all events
        self.immediate_storage_enabled = True  # Flag to enable immediate storage

        # 🎨 VISUALIZATION FIX: Buffer tool events for proper ordering with thinking blocks
        self.visualization_event_buffer = []  # Buffer tool events for visualization tools
        self.visualization_content_buffer = ""  # Buffer tool response content for consolidation
        self.in_visualization_flow = False   # Flag to track if we're processing visualization tools
        self.waiting_for_thinking_block = False  # Flag to track if we're waiting for thinking to flush buffer
        self.visualization_content_sent = False  # Flag to track if consolidated visualization content was sent

        # 🧹 CLEANUP: Simple flag to prevent double cleanup
        self._cleaned_up = False

        # 🧠 EXTENDED THINKING: Track feedback status
        self.extended_thinking_feedback_sent = False  # Flag to track if extended thinking feedback was sent

        # 🔄 MODEL CALL TRACKING: Track which model call we're in to prevent duplicate streaming
        self.model_call_count = 0  # Count of model calls (start events)
        self.model_end_count = 0   # Count of model completions (end events)
        self.in_structured_output_call = False  # Flag to indicate we're in the final structured output call
        self.current_response_start_pos = 0  # Track where current model response starts in accumulated_content

        # ⏰ TIMEOUT TRACKING: Distinguish timeout from user cancellation
        self.timeout_occurred = False  # Flag to track if a timeout occurred
        self.timeout_reason = None     # Store the specific timeout reason

        # 🔄 TOOL CALL LIMITS: Prevent GraphRecursionError by stopping at 18 calls
        self.tool_call_limit_reached = False  # Flag to stop tool calls at 18 to prevent GraphRecursionError at 20

        # 🏷️ GENERIC TAG PROCESSING: Initialize state for handle_chat_model_stream() tag detection
        # These attributes are used by the generic tag processor to handle ANY XML-style tags
        # Tag-specific flags (e.g., thinking_active, analysis_active) are created dynamically
        self.thinking_active = False  # Track if we're inside a <thinking> block (created for backwards compatibility)
        self.pending_content = ""  # Buffer content after tags for next iteration
        self.chunk_buffer = ""  # Buffer for handling split tags across chunks
        self.pending_end = None  # Track which tag type needs an end event emitted

        # 📊 TOKEN TRACKING: Track token counts for responses
        self.current_response_token_count = 0  # Token count for current response being stored
        self.cumulative_token_count = 0  # Total tokens in conversation (optional, for analytics)

        # Actual API-reported token usage from the most recent on_chat_model_end event.
        # Consumed (and cleared) by the next DB write that owns that API call so
        # exactly one row gets the actuals per API invocation.
        self.last_api_token_usage: dict | None = None

        # Persistent cache of the most recent API-reported input/output tokens. Unlike
        # last_api_token_usage, these are not cleared on DB write — they represent the
        # actual context-window state the model just saw/produced, and are surfaced in
        # the token_count streaming event so the FE can show true context usage.
        # Current context size ≈ latest_actual_input_tokens + latest_actual_output_tokens.
        self.latest_actual_input_tokens: int | None = None
        self.latest_actual_output_tokens: int | None = None

        # Cached estimated token counts for system prompt and tool schemas. Computed
        # lazily once per state (agent config is fixed per chat request) and reused
        # across message stores + the token_count streaming event, avoiding repeated
        # tokenizer calls. Persisted to ADKSession so page reload shows the breakdown.
        self.cached_system_tokens: int | None = None
        self.cached_tools_tokens: int | None = None
        self._overhead_computed: bool = False

        # 💾 STORAGE TRACKING: Track what's already been stored to avoid duplicates
        self.user_message_stored = False  # Track if user message was already stored

        # 📝 SUMMARIZATION: Track summarization via rich result objects
        self.summarization_check: Any | None = None  # SummarizationCheck from coordinator
        self.summarization_result: Any | None = None  # SummarizationResult from coordinator

    def cleanup(self) -> None:
        """Clear all accumulated data to prevent memory leaks."""
        if self._cleaned_up:
            return
        self._cleaned_up = True

        self.tools_used.clear()
        self.user_messages.clear()
        self.agent_responses.clear()
        self.tool_call_events.clear()
        self.extracted_thinking_blocks.clear()
        self.stored_responses.clear()
        self.visualization_event_buffer.clear()
        self.visualization_content_buffer = ""
        # Clear monitor to break reference cycles
        if hasattr(self, "monitor") and self.monitor:
            self.monitor.cleanup()
            self.monitor = None


# SECTION 2: Cancellation Context (MOVED FROM orchestration.py)
@dataclass
class CancellationContext:
    """Context for handling conversation cancellation."""
    thread_id: str
    user_content: Any
    user_message_timestamp: float
    request: Any
    tool_call_events: list
    accumulated_content: str = ""
    current_time: float | None = None
    is_timeout: bool = False
    timeout_reason: str | None = None
    # Token counting context
    model_name: str | None = None
    system_prompt: str | None = None
    tools: list | None = None


# SECTION 3: Cancellation Handler (MOVED FROM orchestration.py)
class CancellationHandler:
    """Handles conversation cancellation and timeout scenarios."""

    @staticmethod
    def determine_cancellation_response(context: CancellationContext) -> str:
        """Determine appropriate cancellation response message."""
        if context.is_timeout:
            if context.accumulated_content.strip():
                return context.accumulated_content
            return (
                StreamingConfig.MESSAGES["timeout_with_reason"].format(reason=context.timeout_reason)
                if context.timeout_reason else StreamingConfig.MESSAGES["timeout"]
            )

        # User cancellation
        if (context.accumulated_content and
            len(context.accumulated_content.strip()) > StreamingConfig.MIN_CONTENT_LENGTHS["meaningful"]):
            return context.accumulated_content

        return StreamingConfig.MESSAGES["cancelled"]

    @staticmethod
    def log_cancellation_storage(context: CancellationContext) -> None:
        """Log cancellation storage information."""
        if context.is_timeout:
            logger.info("Storing timed out conversation data for thread %s: %s", context.thread_id, context.timeout_reason)
        elif (context.accumulated_content and
              len(context.accumulated_content.strip()) > StreamingConfig.MIN_CONTENT_LENGTHS["meaningful"]):
            logger.info("Storing completed conversation data for thread %s", context.thread_id)
        else:
            logger.info("Storing cancelled conversation data for thread %s", context.thread_id)


# SECTION 5: State Utilities
def reset_visualization_state(state: Any) -> None:
    """Reset visualization state."""
    state.in_visualization_flow = False
    state.visualization_content_buffer = ""
    state.visualization_content_sent = False


def create_user_message(user_content: Any) -> HumanMessage:
    """Create a HumanMessage from user content using LangChain utilities."""
    if isinstance(user_content, str):
        return HumanMessage(content=user_content)

    if isinstance(user_content, list):
        # Use convert_to_messages for complex content structures
        try:
            messages = convert_to_messages([{"role": "user", "content": user_content}])
            return messages[0] if messages else HumanMessage(content="")
        except Exception:
            # Fallback: convert list to string using LangChain utility if available
            try:
                content_str = get_buffer_string([HumanMessage(content=str(item)) for item in user_content])
                return HumanMessage(content=content_str)
            except Exception:
                return HumanMessage(content=str(user_content))

    return HumanMessage(content=str(user_content))


async def get_summarized_messages_from_checkpoint(checkpointer: Any, config: dict) -> list:
    """Get messages from checkpoint after summarization."""
    try:
        checkpoint = await checkpointer.aget(config)
        if checkpoint and "channel_values" in checkpoint:
            return checkpoint["channel_values"].get("messages", [])
        return []
    except Exception as e:
        logger.error(f"Failed to get summarized messages: {e}")
        return []


def determine_messages_for_agent(
    user_message: HumanMessage,
    summarization_triggered: bool,
    summarized_messages: list,
    recovered_from_db: bool,
    messages_were_cleaned: bool,
    current_messages: list
) -> list:
    """
    Determine which messages to pass to agent based on conversation state.

    The agent receives different message sets depending on the scenario:
    - Post-summarization: Summary + new user message (initializes forked thread)
    - Database recovery: All recovered messages + user message (no checkpoint exists yet)
    - Post-cancellation cleanup: Cleaned messages + user message (prevent validation errors)
    - Normal flow: Just user message (agent loads history from checkpoint)

    Args:
        user_message: The current user message
        summarization_triggered: Whether summarization just occurred
        summarized_messages: Messages after summarization (if triggered)
        recovered_from_db: Whether messages were recovered from database
        messages_were_cleaned: Whether orphaned tool calls were removed
        current_messages: Current messages from checkpoint/database

    Returns:
        List of messages to pass to the agent
    """
    if summarization_triggered and summarized_messages:
        # Right after summarization: include summary + new user message
        # This initializes the forked thread with just the summary and current request
        return summarized_messages + [user_message]

    if recovered_from_db and current_messages:
        # Messages recovered from database (no checkpoint exists)
        # Check if user_message is already the last recovered message (new session race condition:
        # user message stored to DB before checkpoint exists, then recovered and duplicated)
        last_msg = current_messages[-1]
        if (isinstance(last_msg, HumanMessage) and
            isinstance(user_message, HumanMessage) and
            last_msg.content == user_message.content):
            logger.info(f"Skipping duplicate user message - already present in {len(current_messages)} recovered messages")
            return current_messages
        # Must pass recovered messages to agent so they become part of new checkpoint
        logger.info(f"Passing {len(current_messages)} recovered messages + user message to agent")
        return current_messages + [user_message]

    if messages_were_cleaned and current_messages:
        # Messages were cleaned to remove orphaned tool calls after cancellation
        # Must pass cleaned messages to agent to prevent validation errors from LLM provider
        logger.info(f"🔧 Passing {len(current_messages)} cleaned messages (orphaned tool calls removed) + user message to agent")
        return current_messages + [user_message]

    # Normal flow: agent loads history from checkpoint
    return [user_message]


def check_and_create_extended_thinking_feedback(llm_instance: Any, session_id: str) -> str | None:
    """Check if extended thinking was disabled and create user feedback if needed."""
    try:
        if not hasattr(llm_instance, "was_extended_thinking_disabled"):
            return None

        was_disabled, reason = llm_instance.was_extended_thinking_disabled()
        if not was_disabled:
            return None

        logger.info("🧠 Extended thinking was disabled: %s", reason)

        user_message, notification_type = create_user_friendly_fallback_message(reason, None)
        feedback_notification = format_notification_event(
            message=user_message, notification_type=notification_type, session_id=session_id
        )

        logger.info("🧠 Sending enhanced extended thinking feedback: %s", user_message)
        # Import here to avoid circular imports
        from .events import EventFactory
        return EventFactory.create_json_event(feedback_notification)

    except Exception as e:
        logger.warning("🧠 Error checking extended thinking status: %s", e)
        return None


# SECTION 6: Flow Control Functions
async def handle_cancellation(context: CancellationContext) -> None:
    """Handle conversation storage when request is cancelled or timed out."""
    if context.current_time is None:
        context.current_time = time.time()

    try:
        cancellation_response = CancellationHandler.determine_cancellation_response(context)
        cancellation_type = "timed out" if context.is_timeout else "cancelled by user"

        CancellationHandler.log_cancellation_storage(context)

        # User message should already be stored by immediate storage at stream start
        # Skip it here to avoid duplicates
        await store_conversation_messages(
            thread_id=context.thread_id,
            user_content=context.user_content,
            user_message_timestamp=context.user_message_timestamp,
            request=context.request,
            tool_call_events=context.tool_call_events,
            final_response=cancellation_response,
            store_user_message=False,  # Skip - already stored immediately at stream start
            model_name=context.model_name,
            system_prompt=context.system_prompt,
            tools=context.tools
        )

        logger.info("Successfully stored %s conversation for thread %s", cancellation_type, context.thread_id)

    except Exception as storage_error:
        error_type = "timed out" if context.is_timeout else "cancelled"
        logger.error("Failed to store %s conversation: %s", error_type, storage_error)


async def process_conversation_state_and_messages(state: EventStreamState, checkpointer: Any, config: dict) -> tuple[list, bool, dict]:
    """Process conversation state and return messages for the agent.

    Returns:
        Tuple of (final_messages, load_success, updated_config)
        - final_messages: Messages to pass to the agent
        - load_success: Whether state was loaded successfully
        - updated_config: Config to use (may be updated if thread was forked during summarization)
    """
    try:
        # 🔧 FIX: Session initialization is now done earlier in stream_manager.py
        # Removed duplicate call here to avoid race conditions

        current_messages, original_count, load_success, recovered_from_db, messages_were_cleaned = await load_conversation_state(checkpointer, config)

        logger.info("Conversation state loaded: %d messages, load_success: %s, recovered_from_db: %s, messages_were_cleaned: %s",
                    len(current_messages), load_success, recovered_from_db, messages_were_cleaned)

        # Handle auto-summarization (check + execute + retrieve if needed)
        from app.services.summarization.auto_trigger import AutoTriggerHandler

        summarization_triggered, summarized_messages, config = await AutoTriggerHandler.execute_for_streaming(
            state=state,
            current_messages=current_messages,
            load_success=load_success,
            checkpointer=checkpointer,
            config=config
        )

        # Determine which messages to pass to agent based on conversation state
        user_message = create_user_message(state.user_content)
        final_messages = determine_messages_for_agent(
            user_message=user_message,
            summarization_triggered=summarization_triggered,
            summarized_messages=summarized_messages,
            recovered_from_db=recovered_from_db,
            messages_were_cleaned=messages_were_cleaned,
            current_messages=current_messages
        )

        state.user_messages = [state.request.user_input]

        return final_messages, load_success, config

    except Exception as e:
        logger.error("Error processing conversation state: %s", e)

        user_message = create_user_message(state.user_content)
        return [user_message], False, config


async def finalize_stream_processing(state: Any, stream_buffer: dict) -> None:
    """Finalize stream processing by resetting state."""
    # Reset visualization state
    if state:
        reset_visualization_state(state)


# SECTION 7: Unified State Manager (NEW)
class StateManager:
    """Unified facade for state management operations."""

    def __init__(self):
        self.active_states = {}  # Track active streaming states

    def create_state(self, thread_id: str, request: Any, user_content: Any) -> EventStreamState:
        """Create a new EventStreamState."""
        state = EventStreamState(thread_id, request, user_content)
        self.active_states[thread_id] = state
        return state

    def get_state(self, thread_id: str) -> EventStreamState | None:
        """Get an existing state by thread ID."""
        return self.active_states.get(thread_id)

    def remove_state(self, thread_id: str) -> None:
        """Remove and cleanup a state."""
        if thread_id in self.active_states:
            state = self.active_states[thread_id]
            state.cleanup()
            del self.active_states[thread_id]

    def cleanup_all_states(self) -> None:
        """Cleanup all active states."""
        for state in self.active_states.values():
            state.cleanup()
        self.active_states.clear()

    async def handle_cancellation_for_state(self, thread_id: str, accumulated_content: str = "",
                                          is_timeout: bool = False, timeout_reason: str | None = None) -> None:
        """Handle cancellation for a specific state."""
        state = self.get_state(thread_id)
        if not state:
            logger.warning("No state found for thread %s during cancellation", thread_id)
            return

        context = CancellationContext(
            thread_id=thread_id,
            user_content=state.user_content,
            user_message_timestamp=state.user_message_timestamp,
            request=state.request,
            tool_call_events=state.tool_call_events,
            accumulated_content=accumulated_content,
            is_timeout=is_timeout,
            timeout_reason=timeout_reason,
            model_name=state.model_name,
            system_prompt=state.system_prompt,
            tools=state.tools
        )

        await handle_cancellation(context)
        self.remove_state(thread_id)


# Backward compatibility wrapper for orchestration.py
async def handle_main_streaming_loop(agent_stream: Any, state: EventStreamState) -> AsyncGenerator[str, None]:
    """Backward compatibility wrapper for StreamProcessor.handle_main_streaming_loop."""
    # Import here to avoid circular imports
    from .events import StreamProcessor
    async for event in StreamProcessor.handle_main_streaming_loop(agent_stream, state):
        yield event

