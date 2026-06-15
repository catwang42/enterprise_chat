"""
Error handling and event creation for streaming operations.

This module consolidates all error handling functionality including error event creation,
HTTP error handling, and centralized error recovery logic.
"""

import logging
from collections.abc import AsyncGenerator
from typing import Any, ClassVar, Optional

import httpx
from langchain.chains.summarize import load_summarize_chain
from langchain.schema import Document

from app.agents.config import LLMProvider

logger = logging.getLogger(__name__)


def create_error_event(message: str, suggestions: Optional[str] = None, error_type: str = "generic") -> dict:
    """Create a standardized error event for the frontend."""
    full_message = f"⚠️ {message}"
    if suggestions:
        full_message += f"\n\nSuggestions:\n{suggestions}"

    return {
        "content": {
            "role": "assistant",
            "parts": [{"text": full_message}]
        },
        "type": error_type
    }


def create_timeout_error_event(message: str, suggestions: Optional[str] = None) -> dict:
    """Create a standardized error event for timeouts."""
    return create_error_event(message, suggestions, "timeout")


def create_service_error_event(service_name: str) -> dict:
    """Create an error event for service unavailability."""
    return create_timeout_error_event(
        f"The {service_name} service is currently unavailable.",
        "• Try again in a few minutes\n• Ask for a different type of analysis\n• Check if the service is operational",
    )


def create_tool_timeout_event(tool_name: str) -> dict:
    """Create an error event for tool timeouts."""
    return create_timeout_error_event(
        f"The {tool_name} operation timed out after 10 minutes. I'll continue with other available results.",
        "• This tool took longer than expected to complete\n• I'll provide results from any successful operations\n• You can retry this specific operation if needed",
    )


def create_unsupported_tools_error_event() -> dict:
    """Create error event for when model doesn't support tools."""
    return {
        "content": {
            "role": "assistant",
            "parts": [{
                "text": "⚠️ The selected model doesn't support function calling/tools\n\nSuggestions:\n• Try selecting a different model that supports tools (like GPT-4o, Claude, or Gemini)\n• Or ask a question that doesn't require data analysis tools\n• Models like DeepSeek R1 are optimized for reasoning but don't support function calling"
            }]
        }
    }


def handle_http_error(error: httpx.HTTPStatusError, is_streaming: bool = False, service_name: str = "API") -> str:
    """
    Handle HTTP errors and return appropriate error messages or raise exceptions.

    Args:
        error: The HTTP status error
        is_streaming: Whether this is in a streaming context
        service_name: Name of the service for error messages

    Returns:
        Error message string for streaming contexts

    Raises:
        Exception for non-streaming contexts with retryable errors
    """
    # Import here to avoid circular imports
    from app.utils.constants import HTTP_BAD_REQUEST, HTTP_TOO_MANY_REQUESTS

    status_code = error.response.status_code
    logger.error(f"🧠 {service_name} HTTP error: {status_code}")

    # HTTP 500 (Server Error) - Always raise exception for retry/fallback handling
    if status_code >= 500:
        logger.warning(f"🧠 Server error detected - {service_name} is experiencing issues")
        raise Exception(f"{service_name} server error: {status_code}")

    if status_code == HTTP_TOO_MANY_REQUESTS:
        logger.warning(f"🧠 Rate limit exceeded - {service_name} is temporarily unavailable")
        message = f"{service_name} is temporarily rate limited. Please try again in a few moments."
        if is_streaming:
            return message
        raise Exception(message)

    if status_code == HTTP_BAD_REQUEST:
        try:
            error_text = error.response.text
            logger.error(f"🧠 Error response body: {error_text}")

            if "JSON schema is invalid" in error_text or "ValidationException" in error_text:
                logger.warning(f"🧠 Schema validation error detected - {service_name} unavailable")
                message = f"{service_name} is currently unavailable due to compatibility issues. Please try again."
                if is_streaming:
                    return message
                raise Exception(message)
        except Exception as read_error:
            logger.error(f"🧠 Could not read error response body: {read_error}")

    error_message = f"{service_name} HTTP error: {status_code}"
    if is_streaming:
        return error_message
    raise Exception(error_message)


def is_unsupported_tool_error(error: Exception) -> bool:
    """Check if error indicates unsupported tool usage."""
    error_str = str(error)
    return "UnsupportedToolUse" in error_str or "Using tool is not supported by this model" in error_str


def create_server_error_fallback_message() -> str:
    """Create a user-friendly message for persistent server errors."""
    return ("The Extended Thinking API is currently experiencing server issues after multiple retry attempts. "
            "I'll continue with regular reasoning. You may want to try again later or disable Extended Thinking for faster responses.")


class ErrorHandler:
    """Centralized error handling and recovery logic.

    Uses consolidated configuration from StreamingConfig to eliminate duplication.
    """

    @classmethod
    def _determine_error_type(cls, error_str: str, state) -> str:
        """Determine error type from error string."""
        error_lower = error_str.lower()

        # Import here to avoid circular imports
        from .constants import StreamingConfig

        # Check for recursion errors first (special handling)
        if any(keyword in error_lower for keyword in StreamingConfig.RECURSION_KEYWORDS):
            return "recursion_limit_with_summary" if cls._should_generate_summary(state) else "recursion_limit"

        # Check for orphaned tool_use errors (ValidationException about tool_use/tool_result mismatch)
        # This can happen when a request is cancelled during tool execution
        if "validationexception" in error_lower and ("tool_use" in error_lower or "tool_result" in error_lower):
            logger.warning("⚠️ Detected orphaned tool_use error from cancelled request - treating as model_error")
            return "model_error"
        
        # Check for actual input length ValidationExceptions
        if "validationexception" in error_lower and "input is too long" in error_lower:
            return "conversation_too_long"

        # Check other error types
        for keyword, error_type in StreamingConfig.ERROR_TYPE_MAPPING.items():
            if keyword in error_lower:
                return error_type

        return "model_error"

    @staticmethod
    def _should_generate_summary(state) -> bool:
        """Check if summary should be generated for recursion error."""
        if not state:
            return False

        # Import here to avoid circular imports
        from .constants import StreamingConfig

        content_length = len(getattr(state, "accumulated_content", "").strip())
        has_meaningful_content = content_length > StreamingConfig.MIN_CONTENT_LENGTHS["meaningful"]
        has_tool_events = bool(getattr(state, "tool_call_events", []))

        return has_meaningful_content or has_tool_events

    @classmethod
    async def _generate_recursion_summary(cls, state) -> AsyncGenerator[str, None]:
        """Generate and yield summary for recursion errors."""
        summary_content = await cls._get_summary_content(state)

        if summary_content:
            summary_event = cls._create_summary_event(summary_content, state)
            # Import here to avoid circular dependencies
            from .events import EventFactory
            yield EventFactory.create_json_event(summary_event)
            logger.info("Provided recursion error summary to user")
            # Import here to avoid circular imports
            from .storage import ErrorStorageManager
            await ErrorStorageManager.store_summary_to_database(state, summary_content)

    @classmethod
    async def _get_summary_content(cls, state) -> str:
        """Get summary content from state."""
        # Try accumulated content first
        if cls._has_meaningful_accumulated_content(state):
            logger.debug("Using accumulated content for recursion summary")
            return state.accumulated_content.strip()

        # Fall back to tool events
        if getattr(state, "tool_call_events", None):
            return await cls._generate_ai_summary_from_tools(state.tool_call_events)

        return ""

    @staticmethod
    def _has_meaningful_accumulated_content(state) -> bool:
        """Check if state has meaningful accumulated content."""
        # Import here to avoid circular imports
        from .constants import StreamingConfig

        accumulated_content = getattr(state, "accumulated_content", "")
        return accumulated_content and len(accumulated_content.strip()) > StreamingConfig.MIN_CONTENT_LENGTHS["meaningful"]

    @staticmethod
    def _create_summary_event(content: str, state) -> dict:
        """Create a summary event."""
        return {
            "type": "agent_response",
            "content": {"role": "assistant", "parts": [{"text": content}]},
            "session_id": getattr(state, "thread_id", "")
        }

    @classmethod
    async def _generate_ai_summary_from_tools(cls, tool_call_events: list) -> str:
        """Generate AI-powered summary from tool call events."""
        try:
            tool_documents = cls._extract_tool_documents(tool_call_events)

            if tool_documents:
                ai_summary = await cls._generate_llm_summary(tool_documents)
                return cls._format_successful_summary(ai_summary)

            return cls._get_incomplete_analysis_message()

        except Exception as e:
            logger.warning(f"Failed to generate AI summary, using fallback: {e}")
            return cls._get_fallback_summary_message()

    @staticmethod
    def _extract_tool_documents(tool_call_events: list) -> list:
        """Extract tool documents from events."""
        # Import here to avoid circular imports
        from .constants import StreamingConfig

        tool_documents = []
        cfg = StreamingConfig.AI_PROCESSING

        for event in tool_call_events:
            if event.get("type") != "tool_response":
                continue

            parts = event.get("content", {}).get("parts", [])
            if not (parts and "function_response" in parts[0]):
                continue

            func_response = parts[0]["function_response"]
            tool_name = func_response.get("name", "unknown")
            result = func_response.get("response", {}).get("result", "")

            if result and len(str(result)) > StreamingConfig.MIN_CONTENT_LENGTHS["tool_result"]:
                doc_content = f"Tool: {tool_name}\nResult: {str(result)[:cfg['max_content_for_doc']]}"
                tool_documents.append(Document(page_content=doc_content))

        return tool_documents

    @staticmethod
    async def _generate_llm_summary(tool_documents: list) -> str:
        """Generate LLM summary from tool documents."""
        # Local import to avoid circular dependency
        from app.agents.adk_agent import get_llm
        from app.agents.config import LLMProvider
        from .constants import StreamingConfig

        cfg = StreamingConfig.AI_PROCESSING
        summary_llm = get_llm(
            provider=LLMProvider.ANTHROPIC,
            temperature=cfg["summary_temperature"],
            max_tokens=cfg["max_tokens_summary"],
            timeout=cfg["summary_timeout"]
        )

        summarize_chain = load_summarize_chain(summary_llm, chain_type="stuff", verbose=False)
        summary_result = await summarize_chain.ainvoke({"input_documents": tool_documents})
        return summary_result.get("output_text", str(summary_result))

    @staticmethod
    def _format_successful_summary(ai_summary: str) -> str:
        """Format successful AI summary."""
        return (
            f"## Summary of Analysis\n\n"
            f"Based on the data I gathered before reaching the tool call limit:\n\n{ai_summary}\n\n"
            f"💡 **Next Steps**: Feel free to ask follow-up questions to continue exploring the data, "
            f"request specific visualizations, or refine the analysis scope."
        )

    @staticmethod
    def _get_incomplete_analysis_message() -> str:
        """Get message for incomplete analysis."""
        return (
            "## Summary of Analysis\n\n"
            "I was working on gathering data when the tool call limit was reached. "
            "The analysis was in progress but didn't complete.\n\n"
            "💡 **Next Steps**: Please try a more specific query or ask about particular metrics you're interested in."
        )

    @staticmethod
    def _get_fallback_summary_message() -> str:
        """Get fallback summary message."""
        return (
            "## Summary of Analysis\n\n"
            "I gathered some data before reaching the tool call limit, "
            "but encountered an issue generating the summary.\n\n"
            "💡 **Next Steps**: Feel free to ask follow-up questions to continue exploring the data "
            "or request additional analysis."
        )

# Database storage methods moved to storage.py for better organization
