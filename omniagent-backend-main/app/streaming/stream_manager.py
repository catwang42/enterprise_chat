"""
Stream management for agent operations and event processing.

This module provides the StreamingManager class which handles core streaming
operations including agent creation, error handling, and stream processing.
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Union

from opentelemetry import trace as otel_trace
from opentelemetry.semconv_ai import SpanAttributes, TraceloopSpanKindValues

if TYPE_CHECKING:
    from app.streaming.agent_config import AgentConfig, SessionConfig

# Lazy import to avoid circular dependency - create_agent_factory imported in function
from langchain_core.messages import ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langchain_core.runnables import RunnableConfig

from app.agents.config.permissions import should_redact_conversation_messages_for
from app.llm.router import ModelRouter
from app.streaming.agent_config import AgentCacheManager, AgentConfigurationManager
from app.streaming.constants import AGENT_DEFAULT_RECURSION_LIMIT
from app.streaming.content_processing import (
    ContentProcessor,
    StructuredOutputHandler,
)
from app.streaming.events import (
    EventFactory,
    FinalResponseProcessor,
    SessionLogger,
    StreamProcessor,
)
from app.streaming.extended_thinking import should_use_extended_thinking
from app.streaming.state_management import (
    CancellationContext,
    EventStreamState,
    handle_cancellation,
    process_conversation_state_and_messages,
)
from app.streaming.storage import DatabaseManager, handle_final_cleanup
from app.streaming.tool_management import ToolManager
from app.utils.conversation_utils import (
    get_or_create_thread_id,
)
from app.utils.notification_utils import (
    create_user_friendly_fallback_message,
    extract_input_characteristics,
    format_notification_event,
)

logger = logging.getLogger(__name__)


# Event type literals for type safety
EventType = str  # "tool_call" | "tool_response" | "thinking_block" | "agent_response"


@dataclass
class StreamEvent:
    """A single event from the stream with its type and content."""

    type: EventType
    content: str
    raw_event: dict[str, Any]
    timestamp: int  # Order index for chronological sorting


@dataclass
class ConsolidatedStreamResponse:
    """Consolidated response from a non-streaming agent execution."""

    session_id: str
    final_message: str = ""
    events: list[StreamEvent] = field(default_factory=list)  # All events in chronological order
    raw_events: list[dict[str, Any]] = field(default_factory=list)  # Original raw events


def _extract_text_from_event(event_data: dict[str, Any]) -> str:
    """Extract text content from an event's parts structure."""
    content = event_data.get("content", {})
    if isinstance(content, str):
        return content

    # If content is a dict, extract text from parts
    if isinstance(content, dict):
        parts = content.get("parts", [])
        text_parts = []
        for part in parts:
            if isinstance(part, dict) and "text" in part:
                text_parts.append(part["text"])
            elif isinstance(part, str):
                text_parts.append(part)
        return "".join(text_parts)

    return str(content) if content else ""


class AgentDebugger:
    """Handles agent debugging and analysis."""

    @staticmethod
    def log_debug_info(messages: list[Any]) -> None:
        """Log debug information about the agent's current state and tool call balance."""
        logger.debug("Agent called with %d messages:", len(messages))

        # Analyze tool call balance
        tool_messages = [msg for msg in messages if type(msg).__name__ == "ToolMessage"]
        ai_messages_with_tools = [msg for msg in messages if type(msg).__name__ == "AIMessage" and hasattr(msg, "tool_calls") and msg.tool_calls]

        if len(ai_messages_with_tools) > len(tool_messages):
            logger.warning("MISMATCH: More tool calls than results! This causes repetition!")

    @staticmethod
    def log_tool_execution_summary(outputs: list[ToolMessage]) -> None:
        """Log summary of tool execution results."""
        logger.debug("Returning %d tool results to agent:", len(outputs))

        if outputs:
            first_result = outputs[0]
            logger.debug("First tool result - Name: %s, ID: %s",
                       first_result.name, first_result.tool_call_id)


class AgentWorkflow:
    """Handles the creation and management of agent workflow nodes."""

    def __init__(self, llm: Any, tools: list[Any], state_modifier: Union[str, Callable[[list[Any]], list[Any]], None] = None):
        self.llm = llm
        self.tools_to_bind = ToolManager.prepare_tools_for_model(llm, tools)
        self.tools_by_name = ToolManager.create_tools_lookup(self.tools_to_bind)
        self.model_with_tools = llm.bind_tools(self.tools_to_bind)
        self.state_modifier = state_modifier

    async def call_model(self, state: MessagesState) -> dict[str, list[Any]]:
        """Handle model invocation with proper message processing - async streaming only."""
        from langchain_core.messages import AIMessage, SystemMessage

        messages = state["messages"]

        # Log debug information
        AgentDebugger.log_debug_info(messages)

        # Apply state modifier if present
        if self.state_modifier:
            if isinstance(self.state_modifier, str):
                enhanced_instruction = self.state_modifier + "\n\nIMPORTANT: When responding, address only the user's most recent message. Do not repeat or summarize previous parts of the conversation unless specifically asked."
                messages = [SystemMessage(content=enhanced_instruction)] + messages
            elif callable(self.state_modifier):
                messages = self.state_modifier(messages)

        # Truncate tool call IDs for Azure OpenAI compatibility
        processed_messages = []
        for msg in messages:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                truncated_tool_calls = []
                for tc in msg.tool_calls:
                    if hasattr(tc, "id") and len(tc.id) > 40:
                        original_id = tc.id
                        tc.id = tc.id[:40]
                        logger.debug("Truncated tool call ID from %d to %d chars",
                                     len(original_id), len(tc.id))
                    truncated_tool_calls.append(tc)

                new_msg = AIMessage(
                    content=msg.content,
                    tool_calls=truncated_tool_calls,
                    additional_kwargs=getattr(msg, "additional_kwargs", {})
                )
                processed_messages.append(new_msg)
            else:
                processed_messages.append(msg)

        # Apply provider-specific message transformations
        model_name = getattr(self.model_with_tools, "model", "") or getattr(self.model_with_tools, "model_name", "")
        if model_name:
            try:
                processed_messages = ModelRouter.prepare_messages(processed_messages, model_name)
            except Exception as e:
                logger.warning("Failed to apply provider-specific transformations: %s", e)

        # Invoke model with streaming support
        response = await self.model_with_tools.ainvoke(processed_messages)

        # Handle final response processing
        return self._handle_final_response(response)

    def _handle_final_response(self, response: Any) -> dict[str, list[Any]]:
        """Handle the final response processing and logging."""
        # Check if we got tool calls first
        if hasattr(response, "tool_calls") and response.tool_calls:
            # Check if there's thinking content to preserve
            if hasattr(response, "additional_kwargs"):
                thinking_content = response.additional_kwargs.get("thinking_content")
                if thinking_content:
                    logger.debug("Preserving thinking content (%d chars) with tool calls", len(thinking_content))
            return {"messages": [response]}

        # Handle structured responses
        if hasattr(response, "thinking") and hasattr(response, "response"):
            ai_message = StructuredOutputHandler.convert_structured_response_to_ai_message(response)
            return {"messages": [ai_message]}

        # Handle responses with thinking in additional_kwargs
        if hasattr(response, "additional_kwargs"):
            thinking_content = response.additional_kwargs.get("thinking_content")
            has_thinking = response.additional_kwargs.get("has_thinking_block", False)
            if thinking_content and has_thinking:
                logger.debug("Response has thinking block in additional_kwargs: %d chars", len(thinking_content))

        # Log final response details
        if hasattr(response, "tool_calls") and response.tool_calls:
            tool_names = [tc.name if hasattr(tc, "name") else tc.get("name", "unknown") for tc in response.tool_calls]
            logger.debug("Agent responded with tool_calls: %s", tool_names)

        return {"messages": [response]}

    async def execute_tools(self, state: MessagesState, config: RunnableConfig) -> dict[str, list[ToolMessage]]:
        """Execute tools from the last message."""
        from langchain_core.runnables import patch_config

        # Patch config with messages so tools using InjectedToolArg can access them
        patched_config = patch_config(config, configurable={**config.get("configurable", {}), "_messages": state["messages"]})

        outputs = []
        last_message = state["messages"][-1]

        for tool_call in last_message.tool_calls:
            tool_output = await self._execute_single_tool(tool_call, patched_config)
            outputs.append(tool_output)

        # Log execution summary
        AgentDebugger.log_tool_execution_summary(outputs)
        return {"messages": outputs}

    async def _execute_single_tool(self, tool_call: Any, config: RunnableConfig = None) -> ToolMessage:
        """Execute a single tool call with proper error handling and timing."""
        import traceback
        start_time = time.time()

        # First, try to extract tool call info
        try:
            tool_name, tool_args, tool_id = ToolManager.extract_tool_call_info(tool_call)
        except ValueError as e:
            execution_time = time.time() - start_time
            error_traceback = traceback.format_exc()
            logger.exception("Tool call format error")
            return ToolManager.create_tool_message(
                "unknown_tool", "unknown_id", str(e),
                args={}, execution_time=execution_time, status="error",
                error_traceback=error_traceback
            )

        # Now execute the tool with extracted info
        tracer = otel_trace.get_tracer(__name__)
        try:
            logger.debug("Executing tool: %s (ID: %s) with args: %s", tool_name, tool_id, tool_args)

            if tool_name not in self.tools_by_name:
                execution_time = time.time() - start_time
                logger.error("Tool '%s' not found in available tools: %s", tool_name, list(self.tools_by_name.keys()))
                return ToolManager.create_tool_message(
                    tool_name, tool_id, f"Tool '{tool_name}' not found",
                    args=tool_args, execution_time=execution_time, status="error"
                )

            with tracer.start_as_current_span(tool_name) as span:
                span.set_attribute(SpanAttributes.TRACELOOP_SPAN_KIND, TraceloopSpanKindValues.TOOL.value)
                span.set_attribute(SpanAttributes.TRACELOOP_ENTITY_NAME, tool_name)
                span.set_attribute(
                    SpanAttributes.TRACELOOP_ENTITY_INPUT,
                    json.dumps({"inputs": tool_args}, default=str),
                )
                tool_result = await self.tools_by_name[tool_name].ainvoke(tool_args, config=config)
                execution_time = time.time() - start_time
                span.set_attribute(
                    SpanAttributes.TRACELOOP_ENTITY_OUTPUT,
                    json.dumps({"output": tool_result}, default=str),
                )

            return ToolManager.create_tool_message(
                tool_name, tool_id, tool_result,
                args=tool_args, execution_time=execution_time, status="success"
            )

        except Exception as e:
            execution_time = time.time() - start_time
            error_traceback = traceback.format_exc()
            logger.exception("Tool execution failed for %s", tool_name)
            tool_msg = ToolManager.create_tool_message(
                tool_name, tool_id, str(e),
                args=tool_args, execution_time=execution_time, status="error",
                error_traceback=error_traceback
            )
            # Add error type to metadata
            tool_msg.additional_kwargs["tool_execution"]["error_type"] = type(e).__name__
            return tool_msg


def create_react_agent(llm: Any, tools: list[Any], state_modifier: Union[str, Callable[[list[Any]], list[Any]], None] = None, checkpointer: Any = None) -> Any:
    """Create a React agent using LangGraph with structured output support."""

    # Create workflow handler
    workflow_handler = AgentWorkflow(llm, tools, state_modifier)

    async def compact_after_response(state: MessagesState, config: RunnableConfig) -> dict:
        """Compact old tool results after agent finishes responding."""
        from app.core.config import app_config
        from app.streaming.compaction import (
            RetrievalHintCompactionStrategy,
            ToolResultCompactor,
        )

        threshold = app_config.tool_result_compaction_threshold
        logger.info("Compact node running: %d messages, threshold=%d", len(state["messages"]), threshold)
        compactor = ToolResultCompactor(
            strategy=RetrievalHintCompactionStrategy(),
            threshold=threshold,
        )
        updated, tokens_saved = await compactor.compact_messages(state["messages"])

        if tokens_saved > 0:
            try:
                thread_id = config.get("configurable", {}).get("thread_id")
                if thread_id:
                    from app.storage.conversation_service import ConversationService
                    ConversationService.adjust_cumulative_token_count(thread_id, -tokens_saved)
            except Exception as e:
                logger.warning("Failed to adjust token count: %s", e)

            # Return only compacted messages (same IDs → add_messages reducer replaces in place)
            original_ids = {id(m) for m in state["messages"]}
            compacted_only = [m for m in updated if id(m) not in original_ids]
            if compacted_only:
                return {"messages": compacted_only}

        return {"messages": []}

    def agent_route(state: MessagesState) -> str:
        """Route after agent: to tools if tool calls, to compact if done."""
        last_message = state["messages"][-1]
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "tools"
        return "compact"

    # Create the graph
    workflow = StateGraph(MessagesState)
    workflow.add_node("agent", workflow_handler.call_model)
    workflow.add_node("tools", workflow_handler.execute_tools)
    workflow.add_node("compact", compact_after_response)
    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges("agent", agent_route)
    workflow.add_edge("tools", "agent")
    workflow.add_edge("compact", END)

    return workflow.compile(checkpointer=checkpointer)


class StreamingManager:
    """Manages agent streaming operations and event processing."""

    @staticmethod
    def _extract_tool_result(events: list[dict[str, Any]], tool_name: str) -> str:
        """Return the most recent tool_response result for a given tool."""
        for event in reversed(events):
            if not isinstance(event, dict) or event.get("type") != "tool_response":
                continue

            content = event.get("content", {})
            if not isinstance(content, dict):
                continue

            parts = content.get("parts", [])
            if not isinstance(parts, list):
                continue

            for part in parts:
                if not isinstance(part, dict):
                    continue
                function_response = part.get("function_response", {})
                if not isinstance(function_response, dict):
                    continue
                if function_response.get("name") != tool_name:
                    continue

                response_payload = function_response.get("response", {})
                if not isinstance(response_payload, dict):
                    continue

                result = response_payload.get("result", "")
                if isinstance(result, str):
                    return result.strip()
                if result is not None:
                    return str(result).strip()

        return ""

    @staticmethod
    def _looks_like_scorecard(text: str) -> bool:
        """Heuristic to identify if a response already includes scorecard details."""
        lowered = (text or "").lower()
        markers = [
            "evaluation scorecard",
            "run id",
            "dataset id",
            "pass rate",
        ]
        return sum(marker in lowered for marker in markers) >= 3

    @classmethod
    def _apply_eval_scorecard_fallback(cls, current_response: str, events: list[dict[str, Any]]) -> str:
        """
        Ensure generate_eval_scorecard output is surfaced to users.

        If the model did not emit scorecard details, use the tool result directly.
        """
        scorecard = cls._extract_tool_result(events, "generate_eval_scorecard")
        if not scorecard:
            return ""

        if cls._looks_like_scorecard(current_response):
            return ""

        logger.info(
            "Applying eval scorecard fallback from tool output (response_len=%d, scorecard_len=%d)",
            len(current_response or ""),
            len(scorecard),
        )
        return scorecard

    @staticmethod
    def create_fallback_agent(config: Any, checkpointer: Any, real_agent_factory: Callable[[Any], Any]) -> Any:
        """Create a fallback agent with extended thinking disabled."""
        return real_agent_factory(
            checkpointer=checkpointer,
            llm_provider=config.llm_provider,
            openai_model=config.openai_model,
            anthropic_model=config.anthropic_model,
            google_model=config.google_model,
            azure_ai_model=config.azure_ai_model,
            temperature=config.temperature,
            timeout=config.timeout,
            max_tokens=config.max_tokens,
            enable_extended_thinking=False,
            thinking_budget_tokens=config.thinking_budget_tokens
        )

    @staticmethod
    async def handle_extended_thinking_fallback(
        config: Any, thread_id: str, agent: Any,
        final_messages: list[dict[str, Any]], checkpointer: Any
    ) -> tuple[Any, str | None]:
        """Handle extended thinking fallback logic and return appropriate agent."""
        if not config.enable_extended_thinking:
            return agent, False

        try:
            # Extract tools from agent
            agent_tools = []
            if hasattr(agent, "nodes") and "agent" in agent.nodes:
                agent_node = agent.nodes["agent"]
                if hasattr(agent_node, "runnable") and hasattr(agent_node.runnable, "bound"):
                    bound_tools = getattr(agent_node.runnable.bound, "tools", [])
                    agent_tools = [tool.__dict__ if hasattr(tool, "__dict__") else str(tool) for tool in bound_tools]

            system_content = "You are a helpful assistant."  # Fallback
            use_extended, reason, _ = should_use_extended_thinking(final_messages, agent_tools, system_content)

            if not use_extended:
                logger.warning("Input too large for extended thinking - creating fallback agent: %s", reason)

                # Get real agent factory from cache
                cache_key = AgentCacheManager.get_cache_key(config.agent_type, thread_id)
                cached_agent = AgentCacheManager.get_cached_agent(cache_key)

                if cached_agent:
                    real_agent_factory, _ = cached_agent
                    fallback_agent = StreamingManager.create_fallback_agent(config, checkpointer, real_agent_factory)

                    # Send user-friendly feedback
                    input_chars = extract_input_characteristics(final_messages, agent_tools, system_content)
                    user_message, notification_type = create_user_friendly_fallback_message(reason, input_chars)

                    fallback_notification = format_notification_event(
                        message=user_message,
                        notification_type=notification_type,
                        session_id=thread_id
                    )
                    return fallback_agent, json.dumps(fallback_notification) + "\n"

                logger.error("Cache key %s not found, cannot create fallback agent", cache_key)
        except Exception:
            logger.exception("Exception in fallback logic")

        return agent, False

    @staticmethod
    async def handle_stream_error(error: Exception, thread_id: str) -> str | None:
        """Handle streaming errors and return appropriate error event."""
        if isinstance(error, asyncio.CancelledError):
            logger.info("Request cancelled for session %s", thread_id)
            return None

        from app.streaming.errors import (
            create_unsupported_tools_error_event,
            is_unsupported_tool_error,
        )

        if is_unsupported_tool_error(error):
            logger.warning("Model doesn't support tools: %s", error)
            return json.dumps(create_unsupported_tools_error_event()) + "\n"

        # Log error for production
        logger.error("=" * 80)
        logger.error(f"EVENT STREAM ERROR for session {thread_id}")
        logger.error(f"Error type: {type(error).__name__}")
        logger.error(f"Error message: {error!s}")
        logger.error("=" * 80, exc_info=True)

        logger.warning("Could not load conversation state, starting fresh: %s", error)
        error_message = {
            "type": "agent_response",
            "content": "⚠️ **Unable to load conversation history.** Please refresh the page and try again.",
            "session_id": thread_id
        }
        return json.dumps(error_message) + "\n"

    @staticmethod
    async def setup_database_and_agent(
        agent_factory: Callable[[Any], Any],
        thread_id: str,
        user_id: str | None = None,
        agent_type: Any = None,
    ) -> tuple[Any, Any, Any, Any]:
        """Setup database connection and create agent."""
        from app.streaming.agent_config import setup_agent_config

        db_connection = await DatabaseManager.setup_database_connection()
        if db_connection is None:
            error_msg = "Failed to establish database connection"
            raise RuntimeError(error_msg)

        checkpointer = await db_connection.__aenter__()
        agent = agent_factory(checkpointer)
        runnable_config = setup_agent_config(
            thread_id,
            recursion_limit=AGENT_DEFAULT_RECURSION_LIMIT,
            user_id=user_id,
            agent_type=agent_type,
        )

        return agent, runnable_config, checkpointer, db_connection

    @staticmethod
    def extract_agent_context_from_factory(agent_factory: Callable, config: Any) -> tuple[str | None, str | None, list | None]:
        """
        Extract system prompt, model name, and tools from agent factory for token counting.

        Args:
            agent_factory: The agent factory function with metadata attached
            config: Agent configuration (not used anymore, kept for backward compatibility)

        Returns:
            Tuple of (system_prompt, model_name, tools)
        """
        system_prompt = getattr(agent_factory, "_system_prompt", None)
        tools = getattr(agent_factory, "_tools", None)
        model_name = getattr(agent_factory, "_model_name", None)

        # If model_name not on factory, try config configurable dict
        if not model_name and config and hasattr(config, "get"):
            configurable = config.get("configurable", {})
            model_name = (
                configurable.get("anthropic_model") or
                configurable.get("openai_model") or
                configurable.get("google_model") or
                configurable.get("azure_ai_model")
            )

        # Default to gemini if still not found (common default)
        if not model_name:
            model_name = "gemini-2.0-flash-exp"

        return system_prompt, model_name, tools

    @staticmethod
    async def process_agent_stream(
        agent: Any, final_messages: list[dict[str, Any]],
        config: Any, state: EventStreamState
    ) -> AsyncGenerator[str, None]:
        """Process agent stream and yield events."""
        try:
            agent_stream = agent.astream_events(
                {"messages": final_messages}, config=config, version="v2"
            )

            # Stream agent events (summarization events already sent if needed)
            event_count = 0
            async for event_data in StreamProcessor.handle_main_streaming_loop(agent_stream, state):
                event_count += 1
                yield event_data

            # Only yield final response event in non-streaming mode
            # In streaming mode, the accumulated chunks are already streamed in real-time
            is_streaming_mode = getattr(state.request, "stream", True)

            if not is_streaming_mode:
                final_event = await FinalResponseProcessor.handle_final_response_processing(state, state.accumulated_content)
                yield final_event
            else:
                # Fallback for eval workflows: if generate_eval_scorecard ran but no
                # scorecard details were surfaced by the model, emit tool output directly.
                scorecard_fallback = StreamingManager._apply_eval_scorecard_fallback(
                    state.accumulated_content,
                    state.tool_call_events,
                )
                if scorecard_fallback:
                    state.accumulated_content = scorecard_fallback
                    fallback_event = EventFactory.create_agent_response_event(scorecard_fallback, state.thread_id)
                    yield EventFactory.create_json_event(fallback_event)

        except Exception as e:
            logger.error(f"Agent stream error: {e}", exc_info=True)
            raise

    @staticmethod
    async def create_event_stream(
        request: Any, thread_id: str,
        agent_factory: Callable[[Any], Any], user_content: Any, agent_config: Any
    ) -> AsyncGenerator[str, None]:
        """Create the main event stream for the chat agent."""
        state = EventStreamState(thread_id, request, user_content)

        try:
            # Send session init event
            yield json.dumps(EventFactory.create_session_init_event(thread_id), default=str) + "\n"

            # Setup database and agent FIRST to get checkpointer
            user_id = getattr(request, "user_id", None)
            agent_type = getattr(agent_config, "agent_type", None)
            agent, config, checkpointer, db_connection = await StreamingManager.setup_database_and_agent(
                agent_factory, thread_id, user_id=user_id, agent_type=agent_type
            )

            # Inject auth_session_id, username, and groups into RunnableConfig so tools can access them
            if agent_config and hasattr(agent_config, "auth_session_id"):
                config["configurable"]["auth_session_id"] = agent_config.auth_session_id
                config["configurable"]["username"] = agent_config.username
                config["configurable"]["groups"] = agent_config.groups or []

            # Extract agent context for token counting from factory (before agent compilation)
            system_prompt, model_name, tools = StreamingManager.extract_agent_context_from_factory(agent_factory, config)
            state.system_prompt = system_prompt
            state.model_name = model_name
            state.tools = tools

            # Extract agent config that was attached during agent creation
            # This has all the provider/model info from the actual chat request
            agent_config_obj = getattr(agent_factory, "_agent_config", None)
            if agent_config_obj:
                from types import SimpleNamespace

                # Store proper agent config (from chat request, not database)
                state.agent_config = SimpleNamespace(
                    llm_provider=agent_config_obj.llm_provider,
                    openai_model=agent_config_obj.openai_model,
                    anthropic_model=agent_config_obj.anthropic_model,
                    google_model=agent_config_obj.google_model,
                    azure_ai_model=agent_config_obj.azure_ai_model,
                    agent_type=agent_config_obj.agent_type
                )

                logger.debug(
                    f"Using agent config from chat request: "
                    f"provider={agent_config_obj.llm_provider.value}, "
                    f"model={model_name}"
                )
            else:
                logger.warning(
                    "No agent_config attached to agent_factory. "
                    "Summarization may fail if triggered."
                )
                # Fallback: set minimal config
                from types import SimpleNamespace
                state.agent_config = SimpleNamespace(
                    llm_provider=None,
                    openai_model=None,
                    anthropic_model=None,
                    google_model=None,
                    azure_ai_model=None,
                    agent_type=None
                )

            # Initialize session BEFORE storing user message
            try:
                from app.utils.conversation_utils import initialize_conversation_session
                await initialize_conversation_session(request, thread_id)
            except Exception as init_error:
                logger.error("Failed to initialize session: %s", init_error, exc_info=True)
                # Non-fatal: session might already exist, continue anyway

            # Store user message immediately (after session initialization)
            encrypt_message = should_redact_conversation_messages_for(getattr(request, "agent_type", None))
            try:
                from app.storage.conversation_service import ConversationService
                from app.utils.content_utils import extract_text_for_storage

                user_content_str = extract_text_for_storage(user_content)
                token_count = ConversationService.add_message(
                    session_id=thread_id,
                    role="user",
                    content=user_content_str,
                    timestamp=state.user_message_timestamp,
                    user_id=getattr(request, "user_id", None),
                    model_name=state.model_name,
                    system_prompt=state.system_prompt,
                    tools=state.tools,
                    encryption_enabled=encrypt_message,
                    model_id=state.model_name,
                )
                state.user_message_stored = True  # Mark as stored to avoid duplicates
                logger.debug("User message stored immediately for session %s (tokens: %d)", thread_id, token_count)
            except Exception as store_error:
                logger.error("Failed to store user message immediately: %s", store_error)

            try:
                # Generate content preview and log
                content_preview = ContentProcessor.generate_content_preview(user_content)
                logger.info("Streaming agent with input: %s... (thread: %s)", content_preview, thread_id)

                # Check if summarization will be triggered and notify user immediately
                try:
                    from app.services.summarization.threshold_checker import (
                        ThresholdChecker,
                    )

                    check = await ThresholdChecker.check_if_needed(
                        thread_id=thread_id,
                        model_name=state.model_name,
                        system_prompt=state.system_prompt,
                        tools=state.tools
                    )

                    if check.should_trigger:
                        # Store check in state for consistency
                        state.summarization_check = check

                        # Send "in progress" notification immediately
                        from app.streaming.events import (
                            EventFactory as SummaryEventFactory,
                        )
                        start_event = SummaryEventFactory.create_summarization_start_event(
                            thread_id,
                            messages_count=check.messages_count,
                            tokens_before=check.tokens_before
                        )
                        start_event["metadata"]["status"] = "in_progress"
                        yield EventFactory.create_json_event(start_event)

                except Exception as e:
                    # Non-fatal - summarization check failed but conversation can continue
                    logger.warning(f"Failed to check summarization status: {e}")

                # Process conversation state and messages (this does the actual summarization)
                final_messages, _, config = await process_conversation_state_and_messages(state, checkpointer, config)

                # If summarization happened, send result notification immediately
                if state.summarization_result and state.summarization_result.success:
                    from app.streaming.events import EventFactory as SummaryEventFactory

                    result = state.summarization_result

                    # Send summarization_result event
                    result_event = SummaryEventFactory.create_summarization_result_event(
                        thread_id,
                        result.summary_message or "",
                        result.tokens_after
                    )
                    result_event["metadata"]["status"] = "completed"
                    result_event["metadata"]["messages_count"] = result.messages_before
                    result_event["metadata"]["tokens_before"] = result.tokens_before
                    yield EventFactory.create_json_event(result_event)

                # Handle extended thinking fallback
                current_agent, fallback_notification = await StreamingManager.handle_extended_thinking_fallback(
                    agent_config, thread_id, agent, final_messages, checkpointer
                )

                if fallback_notification:
                    yield fallback_notification

                # Process agent stream
                try:
                    async for event in StreamingManager.process_agent_stream(current_agent, final_messages, config, state):
                        yield event

                except Exception as stream_error:
                    logger.error(f"Agent stream processing error: {stream_error}", exc_info=True)
                    raise

            finally:
                await db_connection.__aexit__(None, None, None)

        except asyncio.CancelledError:
            SessionLogger.log_cancellation_details(thread_id, state)
            context = CancellationContext(
                thread_id=thread_id,
                user_content=user_content,
                user_message_timestamp=state.user_message_timestamp,
                request=request,
                tool_call_events=state.tool_call_events,
                accumulated_content=state.accumulated_content,
                model_name=state.model_name,
                system_prompt=state.system_prompt,
                tools=state.tools
            )
            await handle_cancellation(context)
            return

        except Exception as error:
            logger.error(f"Event stream error: {error}", exc_info=True)

            if isinstance(error, asyncio.CancelledError):
                SessionLogger.log_cancellation_details(thread_id, state, "SECONDARY CANCELLATION")
                if not getattr(state, "conversation_stored", False):
                    context = CancellationContext(
                        thread_id=thread_id,
                        user_content=user_content,
                        user_message_timestamp=state.user_message_timestamp,
                        request=request,
                        tool_call_events=state.tool_call_events,
                        accumulated_content=state.accumulated_content,
                        model_name=state.model_name,
                        system_prompt=state.system_prompt,
                        tools=state.tools
                    )
                    await handle_cancellation(context)
                    state.conversation_stored = True
                return

            error_event = await StreamingManager.handle_stream_error(error, thread_id)
            if error_event:
                try:
                    yield error_event
                except Exception:
                    logger.info("Client disconnected during error yield")

        finally:
            # Handle final cleanup
            try:
                await handle_final_cleanup(state, state.accumulated_content)
            except Exception:
                logger.exception("Final cleanup error for %s", thread_id)

    @staticmethod
    async def collect_stream_response(
        request: Any,
        thread_id: str,
        agent_factory: Callable[[Any], Any],
        user_content: Any,
        agent_config: Any
    ) -> ConsolidatedStreamResponse:
        """
        Collect all events from the stream and return a consolidated response.

        Use this for non-streaming mode instead of iterating through create_event_stream().
        Consecutive agent_response events are merged into a single event.

        Args:
            request: The chat request object
            thread_id: The thread/session ID
            agent_factory: Factory function to create the agent
            user_content: The parsed user input content
            agent_config: Agent configuration

        Returns:
            ConsolidatedStreamResponse with events in chronological order
        """
        # Temporary list to collect events before consolidation
        temp_events: list[tuple[str, str, dict[str, Any]]] = []  # (type, content, raw_event)
        raw_events: list[dict[str, Any]] = []
        final_message = ""
        session_id = thread_id

        async for event_str in StreamingManager.create_event_stream(
            request, thread_id, agent_factory, user_content, agent_config
        ):
            try:
                event_data = json.loads(event_str.strip())
                raw_events.append(event_data)

                event_type = event_data.get("type")

                # Extract session_id from events
                if event_data.get("session_id"):
                    session_id = event_data["session_id"]

                # Create temporary event entries for relevant event types
                if event_type == "tool_call":
                    # Extract tool name and args as content
                    parts = event_data.get("content", {}).get("parts", [])
                    func_call = parts[0].get("function_call", {}) if parts else {}
                    content = f"{func_call.get('name', 'unknown')}: {json.dumps(func_call.get('args', {}))}"
                    temp_events.append(("tool_call", content, event_data))

                elif event_type == "tool_response":
                    # Extract tool response content
                    parts = event_data.get("content", {}).get("parts", [])
                    func_response = parts[0].get("function_response", {}) if parts else {}
                    response_data = func_response.get("response", {})
                    func_name = func_response.get("name", "unknown")
                    func_result = response_data.get("result", "")
                    content = json.dumps({ "function_name": func_name, "function_result": func_result }, default=str)
                    temp_events.append(("tool_response", content, event_data))

                elif event_type == "thinking_block":
                    content = _extract_text_from_event(event_data)
                    if content:
                        temp_events.append(("thinking_block", content, event_data))

                elif event_type in ("thinking_chunk", "thinking_stream"):
                    # Accumulate thinking chunks as thinking_block events
                    content = _extract_text_from_event(event_data)
                    if not content and event_type == "thinking_stream":
                        content = event_data.get("content", "")
                    if content:
                        temp_events.append(("thinking_block", content, event_data))

                elif event_type == "agent_response":
                    content = _extract_text_from_event(event_data)
                    if content:
                        temp_events.append(("agent_response", content, event_data))

                elif event_type == "structured_output":
                    # Extract thinking from structured output
                    thinking_block = event_data.get("thinking_block", {})
                    thinking_content = _extract_text_from_event(thinking_block)
                    if thinking_content:
                        temp_events.append(("thinking_block", thinking_content, thinking_block))
                    # Extract response from structured output
                    response = event_data.get("response", {})
                    response_content = _extract_text_from_event(response)
                    if response_content:
                        temp_events.append(("agent_response", response_content, response))

                # Capture final message
                if event_data.get("final"):
                    final_message = _extract_text_from_event(event_data)

            except json.JSONDecodeError:
                logger.warning("Failed to parse event: %s", event_str[:100])
                continue

        # Consolidate consecutive events of the same type (especially agent_response)
        events: list[StreamEvent] = []
        event_index = 0
        i = 0

        # Check if we have a final message (consolidated response)
        has_final_message = bool(final_message)

        while i < len(temp_events):
            event_type, content, raw_event = temp_events[i]

            # Check if this is agent_response and merge consecutive ones
            if event_type == "agent_response":
                merged_content = [content]
                merged_raw_events = [raw_event]
                j = i + 1
                while j < len(temp_events) and temp_events[j][0] == "agent_response":
                    merged_content.append(temp_events[j][1])
                    merged_raw_events.append(temp_events[j][2])
                    j += 1

                # If we have a final message, skip intermediate agent_response events
                # (they're streaming chunks that will be replaced by the final consolidated message)
                if has_final_message:
                    i = j
                    continue

                # Create single merged event
                events.append(StreamEvent(
                    type="agent_response",
                    content="".join(merged_content),
                    raw_event=merged_raw_events[0] if len(merged_raw_events) == 1 else {"merged_events": merged_raw_events},
                    timestamp=event_index
                ))
                event_index += 1
                i = j  # Skip all merged events
            else:
                # Non-agent_response events are added as-is
                events.append(StreamEvent(
                    type=event_type,
                    content=content,
                    raw_event=raw_event,
                    timestamp=event_index
                ))
                event_index += 1
                i += 1

        # If no final message but we have agent responses, concatenate them
        if not final_message:
            agent_responses = [e.content for e in events if e.type == "agent_response"]
            if agent_responses:
                final_message = "".join(agent_responses)

        # Ensure scorecard output is returned even if model omitted it.
        scorecard_fallback = StreamingManager._apply_eval_scorecard_fallback(final_message, raw_events)
        if scorecard_fallback:
            final_message = scorecard_fallback
            events.append(
                StreamEvent(
                    type="agent_response",
                    content=scorecard_fallback,
                    raw_event=EventFactory.create_agent_response_event(scorecard_fallback, session_id),
                    timestamp=len(events),
                )
            )

        return ConsolidatedStreamResponse(
            session_id=session_id,
            final_message=final_message,
            events=events,
            raw_events=raw_events
        )


def _bust_cache_on_expired_oauth_token(
    cache_key: tuple,
    session_id: str,
) -> None:
    """
    Invalidate the agent cache entry if an OAuth MCP token has expired or is
    about to expire (within 60 seconds).

    This prevents the cached MCP client — which bakes the Bearer token into its
    connection headers at creation time — from being reused after the token
    has gone stale during an idle session, which would cause 401 errors on the
    next tool call.

    Checks for token presence directly in the session rather than relying on
    config.enabled_mcps, which is None when Configuration Locked is active.
    Extend `_OAUTH_EXPIRY_KEYS` to cover additional OAuth-authenticated servers.
    """
    import time

    # Map of (access-token Redis key) → (expiry Redis key)
    # Only servers that issue short-lived tokens and store expiry in the session.
    _OAUTH_EXPIRY_KEYS: dict[str, str] = {
        "gitlab_mcp_access_token": "gitlab_mcp_expires_at",
    }

    try:
        from app.routes.oidc import oidc_auth_manager

        for token_key, expiry_key in _OAUTH_EXPIRY_KEYS.items():
            # Only act if this token is actually present in the session
            token = oidc_auth_manager.session_store.get_session_token(session_id, token_key)
            if not token:
                continue

            expires_at_str = oidc_auth_manager.session_store.get_session_token(
                session_id, expiry_key
            )
            # Bust cache when the token is expired/expiring OR when expires_at is
            # absent (token was connected before expiry tracking was added — treat
            # as unknown age and force a refresh attempt).
            if not expires_at_str or time.time() >= float(expires_at_str) - 60:
                reason = "no expiry record" if not expires_at_str else "expired/expiring"
                logger.info(
                    "OAuth token %s has %s — invalidating agent cache for %s",
                    token_key,
                    reason,
                    cache_key,
                )
                AgentCacheManager.invalidate_agent(cache_key)
                return  # Only need to bust once
    except Exception as exc:
        logger.warning("Failed to check OAuth token expiry for cache bust: %s", exc)


async def run_langgraph_agent(config: "AgentConfig", session_config: "SessionConfig") -> tuple[Callable[[Any], Any], Any, str]:
    """
    Run the LangGraph agent with the given configuration and return the agent builder and thread ID.

    Args:
        config: Agent configuration containing provider, models, and settings
        session_config: Session configuration with user and session info

    Returns:
        Tuple of (agent_builder_function, mcp_client, thread_id)
    """
    # Apply configurations in order
    config = AgentConfigurationManager.configure_agent(config)

    # TEMPORARILY DISABLE EXTENDED THINKING FOR MAINTENANCE
    if config.enable_extended_thinking:
        logger.info("Extended thinking temporarily disabled for maintenance")
    config.enable_extended_thinking = False

    # Get thread ID and create cache key
    thread_id = get_or_create_thread_id(session_config.session_id)
    cache_key = AgentCacheManager.get_cache_key(config.agent_type, thread_id)

    logger.info("Agent setup - Type: %s, Provider: %s, Thread: %s", config.get_agent_name(), config.llm_provider, thread_id)

    # Skip cache when using a one-off system prompt override (eval custom runs)
    system_prompt_override = getattr(config, "system_prompt_override", None)

    # Invalidate cache if any OAuth MCP token has expired so the next run
    # reconnects with a freshly-refreshed token rather than hitting 401s.
    # NOTE: Do NOT gate on config.enabled_mcps — it is None when Configuration
    # Locked is active. _bust_cache_on_expired_oauth_token inspects the session
    # directly for stored token keys instead.
    if not system_prompt_override and config.auth_session_id:
        _bust_cache_on_expired_oauth_token(cache_key, config.auth_session_id)

    cached_agent = None if system_prompt_override else AgentCacheManager.get_cached_agent(cache_key)
    if cached_agent is None:
        # Lazy import to avoid circular dependency
        from app.agents.adk_agent import create_agent_factory

        logger.info("Creating new agent factory for %s", cache_key)
        agent_factory, mcp_client = await create_agent_factory(
            username=config.username,
            agent_type=config.agent_type,
            session_id=config.auth_session_id,
            enabled_mcps=config.enabled_mcps,
            mcp_ranking=config.mcp_ranking,
            tool_selections=config.tool_selections,
            selected_skills=config.selected_skills,
            enable_extended_thinking=config.enable_extended_thinking,
            thinking_budget_tokens=config.thinking_budget_tokens,
            is_sub_agent=config.is_sub_agent,
            system_prompt_override=system_prompt_override,
        )

        if agent_factory and not system_prompt_override:
            AgentCacheManager.cache_agent(cache_key, agent_factory, mcp_client)
        elif not agent_factory:
            logger.error("Failed to create agent factory for %s", cache_key)
    else:
        logger.info("Using cached agent factory for %s", cache_key)
        agent_factory, mcp_client = cached_agent

    # Extract context from original agent_factory BEFORE wrapping
    system_prompt = getattr(agent_factory, "_system_prompt", None)
    tools = getattr(agent_factory, "_tools", None)

    # Create agent builder with runtime model selection
    def agent_builder_with_model(checkpointer: Any) -> Any:
        logger.info("Creating agent with temperature: %s", config.temperature)
        return agent_factory(
            checkpointer=checkpointer,
            llm_provider=config.llm_provider,
            openai_model=config.openai_model,
            anthropic_model=config.anthropic_model,
            google_model=config.google_model,
            azure_ai_model=config.azure_ai_model,
            temperature=config.temperature,
            timeout=config.timeout,
            max_tokens=config.max_tokens,
            enable_extended_thinking=config.enable_extended_thinking,
            thinking_budget_tokens=config.thinking_budget_tokens,
            use_non_tracking_gpt_key=config.use_non_tracking_gpt_key
        )

    # Attach the extracted metadata to the wrapper so it can be accessed later
    agent_builder_with_model._system_prompt = system_prompt  # noqa: SLF001
    agent_builder_with_model._tools = tools  # noqa: SLF001

    # Attach model_name based on the LLM provider for token counting
    model_name = ModelRouter.get_model_name_from_config(config, config.llm_provider)
    agent_builder_with_model._model_name = model_name  # noqa: SLF001

    # Attach full agent config for summarization (avoids database lookup)
    agent_builder_with_model._agent_config = config  # noqa: SLF001

    return agent_builder_with_model, mcp_client, thread_id
