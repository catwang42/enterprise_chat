"""
Unified tool call management for streaming operations.

This module consolidates all tool-related functionality including:
- Tool preparation and model-specific transformations
- Tool lookup dictionary creation and management
- Tool call information extraction and formatting
- Tool message creation for execution results
- Tool call monitoring and timeout management
- Tool event handling and processing
- Tool format conversion and compatibility
- Tool call serialization and parsing
- Tool usage detection and response enhancement
"""

import json
import logging
import time
from copy import deepcopy
from typing import Any, Optional

# Import dependencies for tool handling
from langchain_core.messages import ToolMessage
from langchain_core.messages.tool import ToolCall

try:
    from langchain_core.utils.function_calling import convert_to_openai_tool
except ImportError:
    convert_to_openai_tool = None

# Import dependencies for tool event handling
try:
    from app.utils.input_parser_utils import process_plot_text
except ImportError:
    process_plot_text = None

from .constants import (
    AGENT_DEFAULT_RECURSION_LIMIT,
    AGENT_MAX_TOOL_CALLS_WARNING,
    GRACEFUL_TIMEOUT_WARNING,
    LAST_ACTIVITY_TIMEOUT,
    OVERALL_TIMEOUT,
    TOOL_CALL_TIMEOUT,
    TOOL_CALLS_END_MARKER,
    TOOL_CALLS_START_MARKER,
)

logger = logging.getLogger(__name__)

# Constants for tool output processing
OUTPUT_TRUNCATE_LENGTH = 500
S3_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")

# Tool usage detection constants
TOOL_KEYWORDS = ["search", "metric", "data", "table", "query", "get", "find", "analyze", "transport", "booking"]


# SECTION 1: Tool Call Monitoring (MOVED FROM monitoring.py)
class ToolCallMonitor:
    """Monitor tool calls for timeouts and activity tracking."""

    def __init__(self) -> None:
        self.active_calls = {}
        self.call_start_times = {}
        self.last_activity = time.time()
        self.tools_completed_count = 0
        self.total_tool_calls = 0  # Track total tool calls in conversation
        self._tool_call_warning_sent = False  # Track if tool call limit warning was sent

    def start_tool_call(self, tool_name: str) -> None:
        """Start monitoring a tool call."""
        self.active_calls[tool_name] = True
        self.call_start_times[tool_name] = time.time()
        self.total_tool_calls += 1  # Increment total tool call counter
        msg = f"Started monitoring tool call: {tool_name} (total: {self.total_tool_calls})"
        logger.info(msg)

    def end_tool_call(self, tool_name: str) -> None:
        """End monitoring a tool call."""
        if tool_name in self.active_calls:
            elapsed = time.time() - self.call_start_times.get(tool_name, time.time())
            msg = f"Tool call completed: {tool_name} (took {elapsed:.2f}s)"
            logger.info(msg)
            del self.active_calls[tool_name]
            if tool_name in self.call_start_times:
                del self.call_start_times[tool_name]
            self.last_activity = time.time()
            self.tools_completed_count += 1

    def cleanup(self) -> None:
        """Clear all monitoring data to prevent memory leaks."""
        self.active_calls.clear()
        self.call_start_times.clear()
        self.tools_completed_count = 0
        self.total_tool_calls = 0
        self._tool_call_warning_sent = False

    def check_timeouts(self) -> list[str]:
        """Check for timed out tool calls."""
        current_time = time.time()
        timed_out = []

        for tool_name, start_time in self.call_start_times.items():
            if (
                tool_name in self.active_calls
                and (current_time - start_time) > TOOL_CALL_TIMEOUT
            ):
                timed_out.append(tool_name)
                msg = f"Tool call timed out: {tool_name} (>{TOOL_CALL_TIMEOUT}s)"
                logger.warning(msg)

        # Clean up timed out calls
        for tool_name in timed_out:
            self.end_tool_call(tool_name)

        return timed_out

    def is_stuck_after_tools(self) -> bool:
        """Check if we're stuck waiting for response after tools completed."""
        if self.tools_completed_count > 0 and len(self.active_calls) == 0:
            time_since_last_activity = time.time() - self.last_activity
            return time_since_last_activity > LAST_ACTIVITY_TIMEOUT
        return False

    def check_excessive_tool_calls(self) -> tuple[bool, bool]:
        """
        Check if we're approaching or have exceeded reasonable tool call limits.

        Returns:
            tuple[bool, bool]: (should_warn, should_stop)
        """
        should_warn = (
            self.total_tool_calls >= AGENT_MAX_TOOL_CALLS_WARNING and
            not self._tool_call_warning_sent
        )

        should_stop = self.total_tool_calls >= AGENT_DEFAULT_RECURSION_LIMIT - 2  # Stop 2 calls before hard limit to allow graceful summary

        if should_warn:
            self._tool_call_warning_sent = True

        return should_warn, should_stop


# SECTION 2: Tool Call Serialization (MOVED FROM tools.py)
class ToolCallSerializer:
    """Handles serialization and parsing of tool calls."""

    @staticmethod
    def create_from_part(part: dict[str, Any], index: int) -> ToolCall:
        """Create a ToolCall object from a response part."""
        tool_call_id = part.get("id", f"tool_{index}")
        tool_name = part.get("name", "unknown_tool")
        tool_input = part.get("input", {})

        logger.info("🧠 Found tool call: %s (ID: %s)", tool_name, tool_call_id)

        return ToolCall(
            name=tool_name,
            args=tool_input,
            id=tool_call_id
        )

    @staticmethod
    def _convert_to_dict(tc: Any, index: int) -> Optional[dict]:
        """Convert a tool call object to dictionary format."""
        if hasattr(tc, "name"):
            return {
                "name": tc.name,
                "args": tc.args,
                "id": tc.id
            }
        if isinstance(tc, dict):
            return {
                "name": tc.get("name", "unknown_tool"),
                "args": tc.get("args", tc.get("input", {})),
                "id": tc.get("id", f"tool_{index}")
            }

        logger.warning("🧠 Unknown tool call format: %s", type(tc))
        return None

    @classmethod
    def serialize(cls, tool_calls: list[Any], thinking_content: str = "", text_content: str = "") -> str:
        """Serialize tool calls with optional thinking and text content."""
        tool_calls_data = []
        for i, tc in enumerate(tool_calls):
            converted = cls._convert_to_dict(tc, i)
            if converted:
                tool_calls_data.append(converted)

        response_data = {
            "type": "tool_calls",
            "thinking": thinking_content,
            "text": text_content,
            "tool_calls": tool_calls_data
        }

        return f"{TOOL_CALLS_START_MARKER}{json.dumps(response_data)}{TOOL_CALLS_END_MARKER}"

    @classmethod
    def serialize_with_content(cls, tool_calls: list[Any], thinking_content: str, text_content: str) -> str:
        """Serialize tool calls with thinking and text content."""
        return cls.serialize(tool_calls, thinking_content, text_content)

    @staticmethod
    def parse_from_result(result: str) -> Optional[tuple[str, str, list[ToolCall]]]:
        """Parse tool calls from a serialized result string."""
        if not (result.startswith(TOOL_CALLS_START_MARKER) and result.endswith(TOOL_CALLS_END_MARKER)):
            return None

        try:
            json_data = result[len(TOOL_CALLS_START_MARKER):-len(TOOL_CALLS_END_MARKER)]
            response_data = json.loads(json_data)

            thinking_content = response_data.get("thinking", "")
            text_content = response_data.get("text", "")
            tool_calls_data = response_data.get("tool_calls", [])

            tool_calls = []
            for tc_data in tool_calls_data:
                tool_call = ToolCall(
                    name=tc_data["name"],
                    args=tc_data["args"],
                    id=tc_data["id"]
                )
                tool_calls.append(tool_call)

            logger.info("🧠 Parsed %d tool calls from result", len(tool_calls))
            return thinking_content, text_content, tool_calls

        except (json.JSONDecodeError, KeyError):
            logger.exception("🧠 Failed to parse tool call data")
            return None


# SECTION 3: Tool Format Conversion (MOVED FROM tools.py)
class GoogleToolTransformer:
    """Handles Google Gemini model compatibility transformations."""

    @staticmethod
    def _handle_any_of_schema(schema: dict) -> dict:
        """Handle anyOf schemas by selecting the first non-null type."""
        non_null_types = [item for item in schema["anyOf"] if item.get("type") != "null"]
        base_type = non_null_types[0] if non_null_types else schema["anyOf"][0]

        # Preserve schema properties
        transformed = base_type.copy()
        for key in ["title", "default", "description"]:
            if key in schema:
                transformed[key] = schema[key]

        return transformed

    @classmethod
    def _transform_schema_recursive(cls, schema: Any) -> Any:
        """Recursively transform schema to remove Union types."""
        if isinstance(schema, dict):
            if "anyOf" in schema:
                return cls._transform_schema_recursive(cls._handle_any_of_schema(schema))

            return {key: cls._transform_schema_recursive(value) for key, value in schema.items()}

        if isinstance(schema, list):
            return [cls._transform_schema_recursive(item) for item in schema]

        return schema

    @classmethod
    def _transform_single_tool(cls, tool: Any) -> Any:
        """Transform a single tool for Google compatibility."""
        tool_copy = deepcopy(tool)
        if hasattr(tool_copy, "args_schema") and isinstance(tool_copy.args_schema, dict):
            tool_copy.args_schema = cls._transform_schema_recursive(tool_copy.args_schema)

        return tool_copy

    @classmethod
    def transform_for_compatibility(cls, tools: list) -> list:
        """Transform tool schemas to be compatible with Google Gemini models."""
        transformed_tools = []

        for tool in tools:
            try:
                transformed_tools.append(cls._transform_single_tool(tool))
            except Exception:
                logger.warning("🧠 Failed to transform tool %s", getattr(tool, "name", "unknown"))
                transformed_tools.append(tool)

        logger.info("🧠 Transformed %d tools for Google model compatibility", len(tools))
        return transformed_tools


class ToolFormatConverter:
    """Handles tool format conversion between different providers."""

    @staticmethod
    def _convert_openai_to_aws_format(openai_tool: dict, original_tool: Any) -> dict:
        """Convert OpenAI format tool to AWS Bedrock format."""
        function_info = openai_tool.get("function", {})

        return {
            "name": function_info.get("name", getattr(original_tool, "name", str(original_tool))),
            "description": function_info.get("description", getattr(original_tool, "description", "")),
            "input_schema": function_info.get("parameters", {
                "type": "object",
                "properties": {},
                "required": []
            })
        }

    @classmethod
    def convert_to_aws_format(cls, tools: list) -> list:
        """Convert tools to AWS Bedrock format using LangChain built-ins."""
        if not tools:
            return []

        if convert_to_openai_tool is None:
            logger.exception("🧠 Cannot import convert_to_openai_tool - falling back to empty tools")
            return []

        aws_tools = []
        for tool in tools:
            try:
                openai_tool = convert_to_openai_tool(tool)
                aws_tool = cls._convert_openai_to_aws_format(openai_tool, tool)
                aws_tools.append(aws_tool)
                logger.info("🧠 Converted tool: %s", aws_tool["name"])
            except Exception as e:
                logger.warning("🧠 Failed to convert tool %s: %s", getattr(tool, "name", "unknown"), e)
                continue

        logger.info("🧠 Successfully converted %d tools for AWS Bedrock", len(aws_tools))
        return aws_tools

    @staticmethod
    def convert_to_openai_format(tools: list) -> list:
        """Convert tools to OpenAI format using LangChain built-in."""
        if convert_to_openai_tool is None:
            logger.warning("🧠 Cannot import convert_to_openai_tool - returning original tools")
            return tools

        converted_tools = [convert_to_openai_tool(tool) for tool in tools]
        logger.info("🧠 Converted %d tools to OpenAI format", len(converted_tools))
        return converted_tools

    @staticmethod
    def _get_conversion_strategy(provider: str, target_format: str) -> str:
        """Determine the conversion strategy based on provider and format."""
        provider_lower = provider.lower()
        format_lower = target_format.lower()

        if provider_lower == "google" or format_lower == "google":
            return "google"
        if format_lower in ["aws_bedrock", "aws"]:
            return "aws"
        if format_lower == "openai" or provider_lower in ["openai", "anthropic"]:
            return "openai"
        return "default"

    @classmethod
    def convert_for_provider(cls, tools: list, provider: str, target_format: str = "default") -> list:
        """Unified tool conversion for all providers and formats."""
        if not tools:
            return []

        logger.info("🧠 Converting %d tools for provider: %s, format: %s", len(tools), provider, target_format)

        try:
            strategy = cls._get_conversion_strategy(provider, target_format)

            if strategy == "google":
                return GoogleToolTransformer.transform_for_compatibility(tools)
            if strategy == "aws":
                return cls.convert_to_aws_format(tools)
            if strategy == "openai":
                return cls.convert_to_openai_format(tools)
            logger.info("🧠 No specific conversion needed for provider: %s", provider)
            return tools

        except Exception:
            logger.exception("🧠 Failed to convert tools for provider %s", provider)
            return tools


# SECTION 4: Tool Event Processing (MOVED FROM tools.py)
class ToolEventHandlers:
    """Handlers for tool execution events in streaming operations."""

    @staticmethod
    def handle_tool_start(event: dict, session_id: str, monitor: "ToolCallMonitor") -> dict:
        """Handle tool execution start."""
        tool_name = event.get("name", "unknown_tool")
        tool_input = event.get("data", {}).get("input", {})
        monitor.start_tool_call(tool_name)

        return {
            "content": {
                "role": "assistant",
                "parts": [{
                    "function_call": {
                        "name": tool_name,
                        "args": tool_input
                    }
                }]
            },
            "session_id": session_id,
            "type": "tool_call"
        }

    @staticmethod
    def handle_tool_end(event: dict, session_id: str, monitor: "ToolCallMonitor") -> dict:
        """Handle tool end events with enhanced metadata."""
        output_data = event.get("data", {}).get("output", {})

        # End monitoring
        tool_name = output_data.name if hasattr(output_data, "name") else event.get("name", "unknown")
        monitor.end_tool_call(tool_name)

        # Extract structured metadata if available
        metadata = {}
        if hasattr(output_data, "additional_kwargs"):
            metadata = output_data.additional_kwargs.get("tool_execution", {})

        # Get content - either from ToolMessage or fallback
        if hasattr(output_data, "content"):
            content = output_data.content
        else:
            content = str(output_data) if output_data else "Tool completed successfully"

        # No truncation - send full result
        # The frontend will handle display with scrollable sections

        # Include metadata in the event
        tool_event = {
            "type": "tool_response",
            "content": {
                "role": "assistant",
                "parts": [{
                    "function_response": {
                        "name": tool_name,
                        "response": {
                            "result": content,  # Full content, no truncation
                            "metadata": metadata  # Include execution metadata
                        }
                    }
                }]
            },
            "session_id": session_id
        }

        logger.info("Tool end: %s - execution time: %sms",
                    tool_name, metadata.get("execution_time_ms", "N/A"))

        return tool_event

    @staticmethod
    def process_tool_output(tool_name: str, tool_output: str) -> str:
        """
        Process tool output with S3 handling.

        This consolidates the tool output processing logic moved from content_processing.py.

        Args:
            tool_name: Name of the tool
            tool_output: Raw tool output

        Returns:
            Processed tool output
        """
        processed_output = str(tool_output)
        logger.info("🔍 DEBUG: Tool '%s' completed with output length: %d", tool_name, len(processed_output))

        # Log S3/AWS content
        if "s3" in processed_output.lower() or "amazonaws" in processed_output.lower():
            logger.info("🔍 DEBUG: Tool '%s' output contains S3/AWS content: %s...", tool_name, processed_output[:200])

        # Special handling for visualization tools
        if ToolEventHandlers._is_visualization_tool_name(tool_name):
            logger.info("[DEBUG] Visualization tool '%s' RAW output: %r", tool_name, processed_output)
            ToolEventHandlers._log_visualization_debug_info(processed_output)

            if process_plot_text:
                processed_output = process_plot_text(processed_output)
                logger.info("[DEBUG] After process_plot_text: %s...", processed_output[:OUTPUT_TRUNCATE_LENGTH])
            return processed_output
        if ToolEventHandlers._has_s3_content(processed_output):
            # Check for S3 URLs in ALL tool outputs
            logger.info("🎨 Detected S3 URL in %s tool output - processing for real-time display", tool_name)
            if process_plot_text:
                processed_output = process_plot_text(processed_output)
            return processed_output

        # No truncation - return full output
        # The frontend handles display with scrollable sections
        return processed_output

    @staticmethod
    def _is_visualization_tool_name(tool_name: str) -> bool:
        """Check if tool name indicates a visualization tool."""
        return "visualization" in tool_name.lower() or "plot" in tool_name.lower()

    @staticmethod
    def _log_visualization_debug_info(processed_output: str) -> None:
        """Log debug information for visualization tool outputs."""
        logger.info("[DEBUG] Tool output length: %d characters", len(processed_output))
        logger.info("[DEBUG] Tool output first %d chars: %s", OUTPUT_TRUNCATE_LENGTH, processed_output[:OUTPUT_TRUNCATE_LENGTH])

        # Check for different URL patterns using string operations
        # Find S3 URLs
        s3_matches = []
        if "amazonaws.com" in processed_output and "https://" in processed_output:
            # Simple URL extraction
            parts = processed_output.split("https://")
            for part in parts[1:]:  # Skip first part (before first https://)
                # Find end of URL
                url_end = len(part)
                for marker in [" ", '"', "\n", "<", ">", ")"]:
                    idx = part.find(marker)
                    if idx != -1 and idx < url_end:
                        url_end = idx
                url = "https://" + part[:url_end]
                if "amazonaws.com" in url and any(url.lower().endswith(ext) for ext in S3_IMAGE_EXTENSIONS):
                    s3_matches.append(url)

        # Find local plot paths
        local_matches = []
        if "plots/" in processed_output:
            parts = processed_output.split("plots/")
            for part in parts[1:]:
                # Extract filename up to .png
                if ".png" in part:
                    end_idx = part.find(".png") + 4
                    # Check for spaces or quotes before .png
                    filename_part = part[:end_idx]
                    if " " not in filename_part and '"' not in filename_part:
                        local_matches.append("plots/" + filename_part)

        logger.info("[DEBUG] Found S3 URLs: %s", s3_matches)
        logger.info("[DEBUG] Found local paths: %s", local_matches)

    @staticmethod
    def _has_s3_content(content: str) -> bool:
        """Check if content contains S3 URLs using shared utilities."""
        from app.utils.text_processing_utils import URLDetector

        return URLDetector.has_s3_url(content, image_only=True, extensions=S3_IMAGE_EXTENSIONS)


# SECTION 5: Tool Timeout Management (MOVED FROM monitoring.py)
async def check_and_yield_timeouts(
    monitor: ToolCallMonitor,
    conversation_start: float,
    state: Optional[Any] = None
) -> list[tuple[dict, bool]]:
    """Check for various timeout conditions and yield appropriate error events."""
    # Import here to avoid circular imports
    from .errors import create_timeout_error_event, create_tool_timeout_event

    events_to_yield = []
    current_duration = time.time() - conversation_start

    # Check for graceful timeout warning (before actual timeout)
    if (current_duration > GRACEFUL_TIMEOUT_WARNING and
        current_duration <= OVERALL_TIMEOUT and
        not hasattr(monitor, "_warning_sent")):
        # Send warning only once
        monitor._warning_sent = True
        warning_event = create_timeout_error_event(
            f"This conversation has been running for {int(current_duration // 60)} minutes. I'll start wrapping up my response.",
            "• Please let me know if you need me to prioritize any specific part\n• I'll provide a comprehensive summary of what I've found\n• You can continue in a new conversation if needed"
        )
        events_to_yield.append((warning_event, False))  # Non-final warning

    # Check for overall conversation timeout
    if current_duration > OVERALL_TIMEOUT:
        timeout_event = create_timeout_error_event(
            f"This conversation has been running for {OVERALL_TIMEOUT // 60} minutes. I'll provide my response based on the work completed so far.",
            "• The response will include all available results\n• You can start a new conversation for additional queries\n• Consider breaking complex requests into smaller parts"
        )
        events_to_yield.append((timeout_event, False))  # False indicates non-final event - let agent respond gracefully
        # Don't return early - allow agent to provide final response

    # Check for tool timeouts
    timed_out_tools = monitor.check_timeouts()
    for tool_name in timed_out_tools:
        timeout_event = create_tool_timeout_event(tool_name)
        events_to_yield.append((timeout_event, False))  # False indicates non-final event

    # Check if stuck after tools completed
    if monitor.is_stuck_after_tools():
        stuck_event = create_timeout_error_event(
            "I've completed the tool operations and am working on the final response. Let me provide what I have so far.",
            "• All requested tools have finished executing\n• I'll summarize the results now\n• The response may take a moment to complete"
        )
        events_to_yield.append((stuck_event, False))  # False indicates non-final event - let agent respond gracefully

    # Check for excessive tool calls
    should_warn, should_stop = monitor.check_excessive_tool_calls()

    if should_warn:
        warning_event = create_timeout_error_event(
            f"I've made {monitor.total_tool_calls} tool calls searching for your data. Let me summarize what I've found so far.",
"• I've tried multiple approaches to find the information\n• I'll provide a comprehensive summary based on available results\n• Type 'continue' if you want me to keep searching with more tool calls\n• Or consider refining your query if the results aren't sufficient"
        )
        events_to_yield.append((warning_event, False))  # Non-final warning

    if should_stop:
        # Set the flag to prevent further tool calls
        if state:
            state.tool_call_limit_reached = True
            logger.debug("Tool call limit reached at %d calls", monitor.total_tool_calls)

        stop_event = create_timeout_error_event(
            f"I've reached the tool call limit ({monitor.total_tool_calls} calls). Let me provide a final summary based on all the data I've gathered.",
"• I've exhaustively searched available data sources\n• I'll compile the most relevant findings\n• Simply type 'continue' to proceed with additional tool calls\n• Or ask follow-up questions for further analysis"
        )
        events_to_yield.append((stop_event, True))  # Final - force agent to provide summary and stop

    return events_to_yield


# SECTION 6: Unified Tool Manager (NEW)
class ToolManager:
    """Unified tool management operations including preparation, monitoring, and event handling."""

    def __init__(self) -> None:
        self.monitor = ToolCallMonitor()
        self.event_handlers = ToolEventHandlers()
        self.serializer = ToolCallSerializer()
        self.format_converter = ToolFormatConverter()
        self.google_transformer = GoogleToolTransformer()

    # =========================================================================
    # Instance Methods for Streaming Operations
    # =========================================================================

    def start_tool_call(self, tool_name: str) -> None:
        """Start monitoring a tool call."""
        self.monitor.start_tool_call(tool_name)

    def end_tool_call(self, tool_name: str) -> None:
        """End monitoring a tool call."""
        self.monitor.end_tool_call(tool_name)

    def handle_tool_start_event(self, event: dict, session_id: str) -> dict:
        """Handle tool start event."""
        return self.event_handlers.handle_tool_start(event, session_id, self.monitor)

    def handle_tool_end_event(self, event: dict, session_id: str) -> dict:
        """Handle tool end event."""
        return self.event_handlers.handle_tool_end(event, session_id, self.monitor)

    async def check_timeouts(self, conversation_start: float, state: Optional[Any] = None) -> list[tuple[dict, bool]]:
        """Check for timeouts and yield events."""
        return await check_and_yield_timeouts(self.monitor, conversation_start, state)

    # =========================================================================
    # Static Methods for Tool Preparation and Management
    # =========================================================================

    @staticmethod
    def prepare_tools_for_model(llm: Any, tools: list[Any]) -> list[Any]:
        """Prepare tools for the specific model, applying transformations if needed."""
        model_name = getattr(llm, "model", "") or getattr(llm, "model_name", "")

        if not tools or not model_name:
            return tools

        from app.llm.router import ModelRouter

        return ModelRouter.prepare_tools(tools, model_name)

    @staticmethod
    def create_tools_lookup(tools: list[Any]) -> dict[str, Any]:
        """Create a lookup dictionary for tools by name."""
        tools_by_name = {}
        for tool in tools:
            if tool is not None and hasattr(tool, "name") and tool.name:
                tools_by_name[tool.name] = tool
            else:
                logger.warning("Skipping tool without name attribute: %s - %s", type(tool), tool)
        return tools_by_name

    @staticmethod
    def extract_tool_call_info(tool_call: Any) -> tuple[str, dict, str]:
        """Extract tool call information from various formats."""
        if hasattr(tool_call, "name"):
            return tool_call.name, tool_call.args, tool_call.id
        if isinstance(tool_call, dict):
            return tool_call["name"], tool_call["args"], tool_call["id"]
        error_msg = f"Unknown tool_call format: {type(tool_call)}"
        logger.error(error_msg)
        raise ValueError(error_msg)

    @staticmethod
    def create_tool_message(
        tool_name: str,
        tool_id: str,
        result: Any,
        args: dict,
        execution_time: float,
        status: str = "success",
        error_traceback: Optional[str] = None
    ) -> ToolMessage:
        """Create ToolMessage with rich metadata in additional_kwargs."""
        # Serialize result appropriately
        if isinstance(result, str):
            content = result
            result_type = "string"
        else:
            content = json.dumps(result) if not isinstance(result, str) else result
            result_type = "json"

        # Handle error content formatting
        if status == "error":
            content = f"Error executing tool {tool_name}: {result}"
        # For visualization tools, provide a meaningful message instead of just the URL
        elif tool_name in ("python_visualization", "plotly_visualization"):
            # Extract the title from args if available
            title = args.get("title", "Visualization")
            viz_type = args.get("viz_type", "chart")
            content = f"Successfully generated {viz_type} visualization: {title}. The visualization has been saved and is ready for display."

        # Create metadata structure
        metadata = {
            "tool_execution": {
                "tool_name": tool_name,
                "args": args,
                "execution_time_ms": round(execution_time * 1000, 2),
                "status": status,
                "result_type": result_type,
                "result_length": len(content),
                "timestamp": time.time()
            }
        }

        # Add error details if this is an error
        if status == "error":
            if isinstance(result, Exception):
                metadata["tool_execution"]["error_type"] = type(result).__name__
                metadata["tool_execution"]["error_message"] = str(result)
            else:
                # result is already a string error message
                metadata["tool_execution"]["error_message"] = result

            # Add stack trace if provided
            if error_traceback:
                metadata["tool_execution"]["stack_trace"] = error_traceback

        # Create ToolMessage with metadata
        tool_message = ToolMessage(
            content=content,
            name=tool_name,
            tool_call_id=tool_id
        )
        tool_message.additional_kwargs = metadata

        return tool_message

    @staticmethod
    def should_use_tools(response_content: str) -> bool:
        """Check if response content suggests tools should be used."""
        return any(keyword in response_content.lower() for keyword in TOOL_KEYWORDS)

    @staticmethod
    def enhance_tool_call_response(response: Any, tool_names: list[str]) -> Any:
        """Enhance AIMessage with structured tool call metadata."""
        if not hasattr(response, "tool_calls") or not response.tool_calls:
            return response

        # Extract structured tool call data
        tool_call_metadata = []
        for tc in response.tool_calls:
            tool_call_metadata.append({
                "name": tc.name if hasattr(tc, "name") else tc.get("name"),
                "id": tc.id if hasattr(tc, "id") else tc.get("id"),
                "args": tc.args if hasattr(tc, "args") else tc.get("args", {}),
                "timestamp": time.time()
            })

        # Enhance additional_kwargs
        if not hasattr(response, "additional_kwargs"):
            response.additional_kwargs = {}

        response.additional_kwargs["tool_calls_metadata"] = {
            "tool_calls": tool_call_metadata,
            "tool_count": len(tool_call_metadata),
            "tool_names": tool_names
        }

        logger.info("Enhanced AIMessage with metadata for %d tool calls", len(tool_call_metadata))
        return response


class ToolExecutionExtractor:
    """Extract structured tool execution data from LangGraph messages."""

    @staticmethod
    def extract_tool_call_info(ai_message: Any) -> list[dict]:
        """Extract tool call information from AIMessage."""
        from langchain_core.messages import AIMessage

        if not isinstance(ai_message, AIMessage) or not hasattr(ai_message, "tool_calls"):
            return []

        calls = []
        for tc in ai_message.tool_calls:
            calls.append({
                "tool_name": tc.name if hasattr(tc, "name") else tc.get("name"),
                "tool_id": tc.id if hasattr(tc, "id") else tc.get("id"),
                "args": tc.args if hasattr(tc, "args") else tc.get("args", {}),
                "metadata": ai_message.additional_kwargs.get("tool_calls_metadata", {})
            })
        return calls

    @staticmethod
    def extract_tool_result_info(tool_message: ToolMessage) -> dict:
        """Extract tool execution result and metadata."""
        base_info = {
            "tool_name": tool_message.name,
            "tool_call_id": tool_message.tool_call_id,
            "result": tool_message.content,
            "metadata": {}
        }

        # Extract enhanced metadata if available
        if hasattr(tool_message, "additional_kwargs"):
            exec_metadata = tool_message.additional_kwargs.get("tool_execution", {})
            base_info["metadata"] = exec_metadata

        return base_info

    @staticmethod
    def get_tool_execution_summary(messages: list) -> dict:
        """Get summary of all tool executions from message history."""
        from langchain_core.messages import AIMessage, ToolMessage

        summary = {
            "tool_calls": [],
            "tool_results": [],
            "total_execution_time_ms": 0,
            "tools_used": set()
        }

        for msg in messages:
            if isinstance(msg, AIMessage) and hasattr(msg, "tool_calls") and msg.tool_calls:
                for call_info in ToolExecutionExtractor.extract_tool_call_info(msg):
                    summary["tool_calls"].append(call_info)
                    summary["tools_used"].add(call_info["tool_name"])

            elif isinstance(msg, ToolMessage):
                result_info = ToolExecutionExtractor.extract_tool_result_info(msg)
                summary["tool_results"].append(result_info)
                summary["tools_used"].add(result_info["tool_name"])
                exec_time = result_info["metadata"].get("execution_time_ms", 0)
                summary["total_execution_time_ms"] += exec_time

        summary["tools_used"] = list(summary["tools_used"])
        return summary
