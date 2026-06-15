"""
Agent conversation flow utilities for handling message processing and conversation context.
"""

import logging
import re
from typing import Any, ClassVar, NamedTuple, Optional, Union

from langchain_core.messages import SystemMessage

from app.streaming import ThinkingContentProcessor
from app.utils.input_parser_utils import process_plot_text
from app.utils.user_file_utils import process_chat_response_with_export_options

# Optional imports for specific functionality
try:
    from app.streaming import extended_thinking
except ImportError:
    extended_thinking = None

try:
    from app.utils.notification_utils import create_error_feedback_message
except ImportError:
    create_error_feedback_message = None

logger = logging.getLogger(__name__)

# Configuration constants
class Config:
    MAX_RECENT_MESSAGES = 10
    STATE_CHECK_MESSAGE_LIMIT = 5
    MIN_MESSAGES_FOR_COMPARISON = 2
    MIN_AI_RESPONSE_MESSAGES = 2

    UNRELATED_REQUEST_PATTERNS: ClassVar[list[str]] = [
        "execute", "run", "call", "get_user_info", "test", "select 1", "select count",
        "show me", "list", "create", "delete", "update", "help", "explain", "what is", "how to", "debug"
    ]

    CONTEXT_CONTINUATION_PATTERNS: ClassVar[list[str]] = [
        r"\bsame data\b", r"\bprevious\b", r"\bearlier\b", r"\bbefore\b", r"\babove\b", r"\bthat data\b",
        r"\bthose results\b", r"\bthis conversation\b", r"\bwe were\b", r"\bcontinue\b",
        r"\balso\b", r"\btoo\b", r"\bas well\b", r"\binstead\b", r"\brather than\b"
    ]

    FOLLOW_UP_KEYWORDS: ClassVar[list[str]] = [
        "what were we up to", "what was i asking", "what were we doing", "where were we", "what happened"
    ]

    TOPIC_KEYWORDS: ClassVar[dict[str, list[str]]] = {
        "malaysia_drivers_data": ["malaysia", "drivers", "april", "2024", "active drivers"],
        "user_info": ["user_info", "get_user", "user data"],
        "database_queries": ["query", "select", "sql", "presto"],
        "tool_execution": ["execute", "run", "call", "test"]
    }


class InterruptionContext(NamedTuple):
    """Context information for handling conversation interruptions."""
    follow_up_after_interruption: bool
    user_content: Any
    current_topic: Optional[str]
    recent_topics: list[str]


class TextProcessor:
    """Handles text extraction and pattern matching operations."""

    @staticmethod
    def extract_text_from_content(content: Union[str, list, Any]) -> str:
        """Extract text from various content formats (string, multimodal, etc.)."""
        if isinstance(content, str):
            return content.lower()

        if isinstance(content, list):
            text_parts = [
                item.get("text", "") if isinstance(item, dict) and item.get("type") == "text"
                else str(item) for item in content
            ]
            return " ".join(text_parts).lower()

        return str(content).lower()

    @staticmethod
    def has_pattern_match(text: str, patterns: list[str], *, use_regex: bool = False) -> bool:
        """Check if text contains any of the specified patterns."""
        check_func = (lambda p: re.search(p, text)) if use_regex else (lambda p: p in text)
        return any(check_func(pattern) for pattern in patterns)


class TopicAnalyzer:
    """Handles topic identification and analysis from conversation messages."""

    @staticmethod
    def extract_topics_from_messages(messages: list[Any], limit: int = Config.MAX_RECENT_MESSAGES) -> list[str]:
        """Extract topics from conversation messages."""
        topics = set()
        for msg in messages[-limit:]:
            if hasattr(msg, "content") and isinstance(msg.content, str):
                content_lower = msg.content.lower()
                for topic, keywords in Config.TOPIC_KEYWORDS.items():
                    if any(keyword in content_lower for keyword in keywords):
                        topics.add(topic)
        return list(topics)

    @staticmethod
    def identify_current_topic(text: str) -> Optional[str]:
        """Identify the current topic from user text."""
        for topic, keywords in Config.TOPIC_KEYWORDS.items():
            if any(keyword in text for keyword in keywords):
                return topic
        return None

    @staticmethod
    def is_unrelated_request(user_message_text: str) -> bool:
        """Check if the user message is an unrelated request."""
        has_unrelated_pattern = TextProcessor.has_pattern_match(
            user_message_text, Config.UNRELATED_REQUEST_PATTERNS
        )
        has_context_continuation = TextProcessor.has_pattern_match(
            user_message_text, Config.CONTEXT_CONTINUATION_PATTERNS, use_regex=True
        )
        return has_unrelated_pattern and not has_context_continuation


class StateAnalyzer:
    """Handles analysis of conversation state and interruptions."""

    @staticmethod
    def check_incomplete_tool_calls_in_state(current_state: Optional[dict]) -> bool:
        """Check if there are incomplete tool calls in the current state."""
        if not (current_state and "channel_values" in current_state and
                "messages" in current_state["channel_values"]):
            return False

        messages = current_state["channel_values"]["messages"]
        recent_messages = messages[-Config.STATE_CHECK_MESSAGE_LIMIT:]

        return any(
            hasattr(msg, "tool_calls") and msg.tool_calls and
            not any(hasattr(m, "tool_call_id") for m in messages if hasattr(m, "tool_call_id"))
            for msg in recent_messages
        )

    @staticmethod
    def is_incomplete_ai_response(last_messages: list[Any]) -> bool:
        """Check if the last AI response appears incomplete."""
        if len(last_messages) < Config.MIN_AI_RESPONSE_MESSAGES:
            return False

        prev_msg, curr_msg = last_messages[-Config.MIN_AI_RESPONSE_MESSAGES:]
        return (hasattr(prev_msg, "type") and prev_msg.type == "ai" and
                hasattr(curr_msg, "type") and curr_msg.type == "human")


class InterruptionManager:
    """Comprehensive manager for all interruption-related functionality."""

    @staticmethod
    def detect_conversation_interruption(
        cleaned_messages: list[Any],
        original_message_count: int,
        current_state: Optional[dict]
    ) -> tuple[bool, bool, bool]:
        """
        Detect different types of conversation interruptions.

        Returns: (conversation_interrupted, corruption_detected, follow_up_after_interruption)
        """
        if not cleaned_messages:
            return False, False, False

        # Check if messages were cleaned (incomplete tool calls removed)
        if len(cleaned_messages) != original_message_count:
            logger.info("Cleaned incomplete tool calls - clearing tool execution state")
            return True, False, True

        # Check if last message was from user (simple interruption)
        if cleaned_messages[-1].type == "human":
            logger.info("Simple interruption detected")
            return True, False, False

        # Check for incomplete AI response pattern
        if (len(cleaned_messages) >= Config.MIN_MESSAGES_FOR_COMPARISON and
            StateAnalyzer.is_incomplete_ai_response(cleaned_messages[-2:])):
            logger.info("Incomplete AI response detected")
            return True, False, False

        # Check current state for incomplete tool calls
        if StateAnalyzer.check_incomplete_tool_calls_in_state(current_state):
            logger.info("Detected incomplete tool workflow in state")
            return True, False, True

        return False, False, False

    @staticmethod
    def analyze_user_request_context(user_content: Any, cleaned_messages: list[Any]) -> tuple[bool, Optional[str], list[str]]:
        """
        Analyze user request to determine if it's related to previous conversation.

        Returns:
            tuple: (is_unrelated_request, current_topic, recent_topics)
        """
        user_message_text = TextProcessor.extract_text_from_content(user_content)

        # Check if user is asking something completely different
        is_unrelated_request = TextProcessor.has_pattern_match(user_message_text, Config.UNRELATED_REQUEST_PATTERNS)

        # Extract recent topics from conversation history
        recent_topics = TopicAnalyzer.extract_topics_from_messages(cleaned_messages, limit=5)

        # Determine current request topic
        current_topic = TopicAnalyzer.identify_current_topic(user_message_text)

        # Special case for tool execution context
        if (any(keyword in user_message_text for keyword in ["execute", "run", "call"]) and
            any(keyword in user_message_text for keyword in ["tool", "function", "command"])):
            current_topic = "tool_execution"

        # If this is clearly unrelated to recent conversation topics, it's an unrelated request
        if (is_unrelated_request and current_topic and
            current_topic not in recent_topics and len(recent_topics) > 0):
            return True, current_topic, recent_topics

        return False, current_topic, recent_topics

    @staticmethod
    def detect_unrelated_request_from_messages(updated_messages: list[Any]) -> tuple[bool, Optional[str], list[str]]:
        """Detect unrelated requests from message history without interruption context."""
        if len(updated_messages) <= Config.MIN_MESSAGES_FOR_COMPARISON:
            return False, None, []

        # Get the new user message (should be the last message)
        new_user_message = updated_messages[-1]
        if not hasattr(new_user_message, "content"):
            return False, None, []

        # Extract user message text for analysis
        user_message_text = TextProcessor.extract_text_from_content(new_user_message.content)

        # Check if this is an unrelated request
        if not TopicAnalyzer.is_unrelated_request(user_message_text):
            return False, None, []

        recent_topics = TopicAnalyzer.extract_topics_from_messages(
            updated_messages, limit=Config.MAX_RECENT_MESSAGES
        )

        # Determine current request topic
        current_topic = TopicAnalyzer.identify_current_topic(user_message_text)

        # Special cases for specific query patterns
        if any(keyword in user_message_text for keyword in ["select 1", "select count", "execute.*query", "run.*query"]):
            current_topic = "database_queries"

        # Check if this is a completely unrelated request
        is_unrelated = len(recent_topics) > 0 and (not current_topic or current_topic not in recent_topics)

        return is_unrelated, current_topic, recent_topics

    @staticmethod
    def create_context_messages(
        cleaned_messages: list[Any],
        new_message: Any,
        context: InterruptionContext
    ) -> list[Any]:
        """Create appropriate context messages based on interruption type."""

        if context.follow_up_after_interruption:
            # Analyze if this is a completely unrelated new request vs a follow-up
            is_unrelated_request, _, _ = InterruptionManager.analyze_user_request_context(context.user_content, cleaned_messages)

            if (is_unrelated_request and context.current_topic and
                context.current_topic not in context.recent_topics and len(context.recent_topics) > 0):
                return ContextMessageBuilder.create_fresh_start_context(new_message)
            return ContextMessageBuilder.create_interruption_context(cleaned_messages, new_message)

        # Simple interruption - check if it's a context question
        user_message_lower = TextProcessor.extract_text_from_content(context.user_content)
        is_context_question = TextProcessor.has_pattern_match(user_message_lower, Config.FOLLOW_UP_KEYWORDS)

        if is_context_question:
            return ContextMessageBuilder.create_context_summary_messages(cleaned_messages, new_message)
        # Just continue with the cleaned messages (no corruption, just cancelled)
        return [*cleaned_messages, new_message]

    @staticmethod
    def handle_unrelated_request_in_normal_flow(updated_messages: list[Any]) -> list[Any]:
        """Detect and handle unrelated requests even without interruption."""
        is_unrelated, current_topic, recent_topics = InterruptionManager.detect_unrelated_request_from_messages(updated_messages)

        if not is_unrelated:
            return updated_messages

        new_user_message = updated_messages[-1]
        user_message_text = TextProcessor.extract_text_from_content(new_user_message.content)

        # This is a completely unrelated new request - start fresh
        fresh_start_context = SystemMessage(
            content="The user is starting a new, unrelated request. "
            "Respond directly to their new request without any reference to previous topics or conversations. "
            "Focus only on what they are asking now."
        )
        logger.info("🔄 Starting fresh conversation for unrelated request: '%s...' (current_topic: %s, recent_topics: %s)",
                   user_message_text[:50], current_topic, recent_topics)
        return [fresh_start_context, new_user_message]


class ContextMessageBuilder:
    """Builds appropriate context messages for different conversation scenarios."""

    @staticmethod
    def create_fresh_start_context(new_message: Any) -> list[Any]:
        """Create messages for a fresh start conversation."""
        fresh_start_context = SystemMessage(
            content="The user is starting a new, unrelated request after interrupting a previous conversation. "
            "Respond directly to their new request without any reference to previous topics or conversations."
        )
        logger.info("Starting fresh conversation for unrelated request (session)")
        return [fresh_start_context, new_message]

    @staticmethod
    def create_interruption_context(cleaned_messages: list[Any], new_message: Any) -> list[Any]:
        """Create messages preserving history with tool workflow clearing."""
        interruption_context = SystemMessage(
            content="IMPORTANT: The user has sent a new message after interrupting the previous tool execution. "
            "DO NOT continue or complete any previous tool calls or workflows. "
            "ANY incomplete tool calls from the conversation history have been cancelled and should be ignored. "
            "Focus ONLY on responding to the user's current question. "
            "The conversation history is preserved for context."
        )
        updated_messages = [*cleaned_messages, interruption_context, new_message]
        logger.info("Preserved conversation history with tool workflow clearing (%d total messages)", len(updated_messages))
        return updated_messages

    @staticmethod
    def create_context_summary_messages(cleaned_messages: list[Any], new_message: Any) -> list[Any]:
        """Create messages for context summary questions."""
        context_message = SystemMessage(
            content="The user is asking about the conversation context. "
            "Provide a helpful summary of what was discussed in the conversation history. "
            "Be concise and focus on the key topics and questions the user asked about."
        )
        logger.info("Adding context guidance for summary question")
        return [*cleaned_messages, context_message, new_message]


class ThinkingProcessor:
    """Handles extraction and processing of thinking content from responses."""

    @staticmethod
    def extract_tool_call_thinking(accumulated_content: str) -> tuple[str, Optional[str]]:
        """Extract thinking content from tool call blocks using shared utilities."""
        from app.utils.text_processing_utils import TagExtractor

        cleaned_content, extracted_thinking = TagExtractor.extract_thinking_block(
            accumulated_content,
            remove_from_original=True
        )

        # Check if tags were found (cleaned_content != original means tags were present)
        if cleaned_content != accumulated_content:
            logger.info("🔧 Extracted tool call thinking content: %d chars", len(extracted_thinking))
            logger.info("🔧 Cleaned accumulated content after removing thinking block: %d chars", len(cleaned_content))
            return cleaned_content, extracted_thinking

        return accumulated_content, None

    @staticmethod
    def retrieve_from_extended_thinking_cache(accumulated_content: str) -> tuple[str, Optional[str]]:
        """Retrieve thinking content from extended thinking cache."""
        if extended_thinking is None:
            logger.warning("Extended thinking module not available")
            return accumulated_content, None

        try:
            cache_stats = extended_thinking.get_cache_stats()
            logger.info("🔧 DEBUG: Cache contains %d entries: %s",
                       cache_stats["total_entries"], cache_stats["entries"])

            if cache_stats["total_entries"] > 0:
                # Get the most recent cache entry
                for cache_key in reversed(cache_stats["entries"]):
                    cached_output = extended_thinking.get_structured_output(cache_key)
                    if cached_output and hasattr(cached_output, "thinking") and hasattr(cached_output, "response"):
                        extracted_thinking = cached_output.thinking
                        cached_response = cached_output.response
                        logger.info("🔧 DEBUG: Retrieved thinking content from cache: %d chars", len(extracted_thinking))
                        logger.info("🔧 DEBUG: Retrieved response content from cache: %d chars", len(cached_response))

                        # Use cached response if accumulated content is empty
                        if not accumulated_content.strip() and cached_response.strip():
                            accumulated_content = cached_response
                            logger.info("🔧 DEBUG: Using cached response content as accumulated_content")

                        return accumulated_content, extracted_thinking

        except (AttributeError, KeyError, ImportError) as e:
            logger.warning("🔧 DEBUG: Failed to retrieve from cache: %s", str(e))

        return accumulated_content, None

    @staticmethod
    def handle_empty_extended_thinking_response(extracted_thinking_content: str) -> str:
        """Handle case where extended thinking produced no separate response."""
        logger.info("🧠 Extended thinking produced no separate response - using thinking content")

        if extracted_thinking_content and extracted_thinking_content.strip():
            return f"Analysis: {extracted_thinking_content}"

        if create_error_feedback_message is None:
            return "Error: Extended thinking produced no response"

        error_message, _ = create_error_feedback_message("model_error", "Extended thinking produced no response")
        return error_message


async def process_final_response(
    accumulated_content: str,
    request: Any,  # ADKAgentChatRequest
    *,
    thinking_streamed_in_realtime: bool = False
) -> tuple[str, Optional[str]]:
    """
    Process the final accumulated response content and handle thinking/response separation.

    Args:
        accumulated_content: The accumulated content from streaming
        request: The request object
        thinking_streamed_in_realtime: Whether thinking was already processed during streaming

    Returns:
        tuple[str, str]: (cleaned_response, extracted_thinking_content)
    """
    # Extract tool call thinking patterns if present
    accumulated_content, extracted_thinking_content = ThinkingProcessor.extract_tool_call_thinking(accumulated_content)

    # Handle thinking tags based on streaming and storage approach
    has_extended_thinking = getattr(request, "enable_extended_thinking", False)
    should_process_thinking = has_extended_thinking or thinking_streamed_in_realtime or extracted_thinking_content

    if should_process_thinking:
        logger.info("🧠 Processing accumulated content: %d chars - '%s...'",
                   len(accumulated_content), accumulated_content[:200])

        # Try to retrieve from extended thinking cache if enabled
        if has_extended_thinking:
            accumulated_content, cache_thinking = ThinkingProcessor.retrieve_from_extended_thinking_cache(accumulated_content)
            if cache_thinking and not extracted_thinking_content:
                extracted_thinking_content = cache_thinking

        # Filter thinking from final response
        cleaned_content = ThinkingContentProcessor.filter_tags(accumulated_content)
        logger.info("🧠 After filtering thinking tags: %d chars - '%s...'",
                   len(cleaned_content), cleaned_content[:100])

        # Handle empty response from extended thinking
        if not cleaned_content.strip() and has_extended_thinking:
            cleaned_content = ThinkingProcessor.handle_empty_extended_thinking_response(extracted_thinking_content)
    else:
        # Regular thinking: preserve thinking tags for post-refresh parsing
        cleaned_content = accumulated_content

    # Normalize GPT-5 markdown formatting issues (inline lists without newlines)
    model_name = getattr(request, 'openai_model', '') or getattr(request, 'anthropic_model', '')
    if model_name:
        from app.streaming.content_processing import ContentProcessor
        cleaned_content = ContentProcessor.normalize_gpt5_markdown(cleaned_content, model_name)

    # S3 URLs are already processed during streaming in events.py
    final_response = cleaned_content

    # Add export options to response if exportable data is detected
    try:
        # Extract agent context from request
        agent_name = getattr(request, 'agent_name', None)
        query = getattr(request, 'text', None)

        # Process response to show export options when data is detected
        # NOTE: Currently disabled as export links are not functional
        enhanced_response = process_chat_response_with_export_options(
            text=final_response,
            agent_name=agent_name,
            query=query,
            show_export_options=False  # Disabled until export functionality is implemented
        )

        return enhanced_response, extracted_thinking_content

    except Exception as e:
        logger.warning(f"Export options processing failed: {e}")
        # Fall back to original response if processing fails
        return final_response, extracted_thinking_content
