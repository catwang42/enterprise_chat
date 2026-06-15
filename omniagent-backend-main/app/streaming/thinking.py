"""
Real-time thinking analysis for streaming operations.

This module consolidates thinking-related functionality including:
- Real-time thinking analysis and pattern detection
- Structured output thinking handling
- Thinking event creation and management
- Thinking content processing, formatting, and extraction
"""

import logging
import re
import time
from typing import Any, Optional

# Import dependencies that are used in the module
# Note: Some imports are done locally to avoid circular dependencies

logger = logging.getLogger(__name__)

# Constants
MIN_TEXT_CONTENT_LENGTH = 20
THINKING_CONFIDENCE_THRESHOLD = 0.7
MAX_EARLY_SENTENCES = 2
MIN_SENTENCE_LENGTH = 20
MIN_WORD_COUNT = 3
SENTENCE_TERMINATORS = [".", "!", "?", "\n"]

# Thinking content processing constants
FALLBACK_THINKING_MESSAGE = "I've analyzed your request. Let me take action to help you with this task using the available tools."

# Thinking patterns
REASONING_PATTERNS = [
    r"I\'ll (?:call|use|get|retrieve|fetch|run|search for|look up|check) (.+)",
    r"Let me (?:call|use|get|retrieve|fetch|run|search for|look up|check) (.+)",
]

RESULT_MARKERS = [
    r"Here\'s", r"Here are", r"Found", r"Results:",
    r"#{2,4} ",  # Markdown headers
    r"\*\*[^*]+\*\*",  # Bold headers
    r"(?:Perfect|Great|Excellent)!",
    r"\| .+ \|",  # Table rows
]

# Scoring weights
REASONING_INDICATORS = [
    ("i'll", 0.3), ("let me", 0.3), ("i need to", 0.4), ("i should", 0.3),
    ("first", 0.2), ("next", 0.2), ("then", 0.2), ("now", 0.2),
    ("to help", 0.3), ("to get", 0.2), ("to find", 0.2), ("to retrieve", 0.3),
    ("tool", 0.4), ("query", 0.3), ("search", 0.2), ("call", 0.2),
]

RESULT_INDICATORS = [
    "here's", "here are", "found", "results", "shows", "contains",
    "perfect!", "great!", "excellent!", "successfully", "completed"
]

ACTION_WORDS = ["will", "get", "find", "search", "look", "check", "call", "use"]


def get_min_text_content_length() -> int:
    """Get minimum text content length, avoiding circular imports."""
    try:
        from app.utils.constants import MIN_TEXT_CONTENT_LENGTH as MIN_LENGTH
        return MIN_LENGTH
    except ImportError:
        return MIN_TEXT_CONTENT_LENGTH


def generate_fallback_thinking(tools_used: list) -> str:
    """Generate fallback thinking content if no thinking was detected during streaming."""
    if not tools_used:
        return ""

    tool_names = [tool.replace("_", " ") for tool in tools_used]

    if len(tool_names) == 1:
        return f"I'll call the {tool_names[0]} tool to get the information you requested."

    return f"I'll use the {', '.join(tool_names)} tools to get the information you requested."


class ThinkingAnalysisEngine:
    """Provides analysis methods for detecting and scoring thinking content."""

    @staticmethod
    def matches_reasoning_pattern(sentence: str) -> bool:
        """Check if sentence matches any reasoning pattern."""
        return any(re.search(pattern, sentence, re.IGNORECASE) for pattern in REASONING_PATTERNS)

    @staticmethod
    def calculate_thinking_score(sentence: str) -> float:
        """Calculate confidence score for whether sentence contains thinking/reasoning."""
        score = 0.0
        sentence_lower = sentence.lower()

        # Add positive score for reasoning indicators
        for indicator, weight in REASONING_INDICATORS:
            if indicator in sentence_lower:
                score += weight

        # Subtract score for result indicators
        for indicator in RESULT_INDICATORS:
            if indicator in sentence_lower:
                score -= 0.5

        # Bonus for substantial sentences
        if len(sentence) > MIN_SENTENCE_LENGTH and sentence.count(" ") > MIN_WORD_COUNT:
            score += 0.1

        # Bonus for complete thoughts
        if sentence.endswith((".", "!", "?")):
            score += 0.1

        return max(0.0, min(1.0, score))

    @staticmethod
    def is_early_reasoning(sentence: str, sentence_count: int) -> bool:
        """Check if sentence is likely reasoning based on early position."""
        if sentence_count > MAX_EARLY_SENTENCES:
            return False

        sentence_lower = sentence.lower()
        has_action = any(word in sentence_lower for word in ACTION_WORDS)
        is_result = any(re.search(marker, sentence, re.IGNORECASE) for marker in RESULT_MARKERS)

        return has_action and not is_result

    @staticmethod
    def create_thinking_event(sentence: str) -> dict:
        """Create a thinking stream event."""
        return {
            "type": "thinking_stream",
            "content": sentence,
            "timestamp": time.time()
        }

    @classmethod
    def analyze_sentence(cls, sentence: str, sentence_count: int) -> Optional[dict]:
        """Analyze sentence for thinking content using multiple methods."""
        # Method 1: Pattern matching
        if cls.matches_reasoning_pattern(sentence):
            logger.info("🧠 Thinking detected (pattern): %s...", sentence[:100])
            return cls.create_thinking_event(sentence)

        # Method 2: Semantic scoring
        thinking_score = cls.calculate_thinking_score(sentence)
        if thinking_score > THINKING_CONFIDENCE_THRESHOLD:
            logger.info("🧠 Thinking detected (semantic): %s... (score: %f)", sentence[:100], thinking_score)
            return cls.create_thinking_event(sentence)

        # Method 3: Position-based analysis
        if cls.is_early_reasoning(sentence, sentence_count):
            logger.info("🧠 Thinking detected (position): %s...", sentence[:100])
            return cls.create_thinking_event(sentence)

        return None


class StreamingThinkingAnalyzer:
    """Real-time analyzer for detecting and streaming thinking content."""

    def __init__(self, session_id: str, *, enable_extended_thinking: bool = False) -> None:
        self.session_id = session_id
        self.enable_extended_thinking = enable_extended_thinking
        self.content_buffer = ""
        self.thinking_streamed = False
        self.sentences = []
        self.current_sentence = ""
        self.analysis_engine = ThinkingAnalysisEngine()

    def add_content_chunk(self, chunk: str) -> Optional[dict]:
        """Add content chunk and analyze for thinking patterns."""
        if self.enable_extended_thinking or self.thinking_streamed:
            return None

        self.content_buffer += chunk
        self.current_sentence += chunk

        # Check for sentence completion
        if any(term in chunk for term in SENTENCE_TERMINATORS):
            sentence = self.current_sentence.strip()
            if sentence:
                self.sentences.append(sentence)
                self.current_sentence = ""

                thinking_event = self.analysis_engine.analyze_sentence(sentence, len(self.sentences))
                if thinking_event:
                    self.thinking_streamed = True
                    return thinking_event

        return None

    def get_fallback_thinking(self, tools_used: list) -> Optional[str]:
        """Generate fallback thinking if none was detected during streaming."""
        if self.thinking_streamed or not tools_used:
            return None
        return generate_fallback_thinking(tools_used)


class ThinkingProcessor:
    """Handles thinking content processing operations."""

    @staticmethod
    def process_thinking_block_content(adk_event: dict, state: Any) -> None:
        """Process thinking block content from ADK event."""
        if not (state and adk_event):
            return

        thinking_parts = adk_event.get("content", {}).get("parts", [])

        for part in thinking_parts:
            if "text" not in part:
                continue

            thinking_content = ThinkingProcessor.extract_thinking_content(part["text"])

            if thinking_content:
                state.extracted_thinking_blocks.append(thinking_content)
                state.extracted_thinking_content = thinking_content
                logger.info("🔧 NON-EXTENDED thinking: Captured thinking block #%d", len(state.extracted_thinking_blocks))

    @staticmethod
    def extract_thinking_content(thinking_text: str) -> str:
        """Extract thinking content from text using shared utilities."""
        from app.utils.text_processing_utils import TagExtractor

        result = TagExtractor.extract_thinking_block(thinking_text)
        return result if result != thinking_text else thinking_text.strip()


# Function moved to events.py for better organization


async def process_structured_thinking_content(thinking_block: dict, event: dict, state: Any) -> None:
    """Process thinking content from structured output."""
    if state and thinking_block:
        await process_thinking_content(thinking_block, event, state)


async def process_thinking_content(thinking_block: dict, event: dict, state: Any) -> None:
    """Process thinking content from structured output."""
    thinking_parts = thinking_block.get("content", {}).get("parts", [])
    for part in thinking_parts:
        if "text" in part:
            thinking_text = part["text"]
            thinking_content = ThinkingProcessor.extract_thinking_content(thinking_text)
            if thinking_content:
                is_extended_thinking = "EnterpriseGPTChatAnthropic" in str(event.get("name", ""))

                if is_extended_thinking:
                    # Import here to avoid circular imports
                    try:
                        from .storage import StorageManager
                        await StorageManager.store_thinking_block_immediately(state, thinking_content, is_extended_thinking=True)
                        logger.info("🔧 EXTENDED thinking: Immediately stored thinking block #%d: %d chars", len(state.extracted_thinking_blocks) + 1, len(thinking_content))
                    except ImportError:
                        logger.warning("🔧 Could not import StorageManager for immediate thinking storage")
                else:
                    logger.info("🔧 NON-EXTENDED thinking: Skipping immediate storage, will use final cleanup with fixed timestamp")

                state.extracted_thinking_blocks.append(thinking_content)
                state.extracted_thinking_content = thinking_content


class ThinkingContentProcessor:
    """Handles processing, formatting, and extraction of thinking content."""

    @staticmethod
    def format_response(thinking_content: str, text_content: str) -> str:
        """Format response with thinking content."""
        if not thinking_content:
            return text_content or ""

        min_length = get_min_text_content_length()
        if not text_content or len(text_content.strip()) < min_length:
            logger.warning("🧠 Extended thinking produced no text response - model didn't complete the task")
            text_content = FALLBACK_THINKING_MESSAGE

        formatted_response = f"<thinking>\n{thinking_content}\n</thinking>\n\n{text_content}"
        logger.info("🧠 Extended thinking response formatted: %d chars", len(formatted_response))
        return formatted_response

    @staticmethod
    def process_content_parts(content_parts: list) -> tuple[str, str, list]:
        """Process response content parts and extract thinking, text, and tool calls."""
        try:
            from .tool_management import ToolCallSerializer
        except ImportError:
            ToolCallSerializer = None

        thinking_content = ""
        text_content = ""
        tool_calls = []

        for part in content_parts:
            part_type = part.get("type")
            if part_type == "thinking":
                thinking_content = part.get("thinking", "")
                logger.info("🧠 Found thinking content: %d characters", len(thinking_content))
            elif part_type == "text":
                text_content = part.get("text", "")
                logger.info("🧠 Found text content: %d characters", len(text_content))
            elif part_type == "tool_use" and ToolCallSerializer:
                tool_call = ToolCallSerializer.create_from_part(part, len(tool_calls))
                tool_calls.append(tool_call)

        return thinking_content, text_content, tool_calls

    @staticmethod
    def wrap_content(content: str) -> str:
        """Wrap content with native thinking format for streaming."""
        return content

    @staticmethod
    def extract_from_content(content: str) -> tuple[str, str]:
        """Extract thinking content from text that may contain thinking tags."""
        start_tag = "<thinking>"
        end_tag = "</thinking>"

        start_idx = content.find(start_tag)
        if start_idx == -1:
            return "", content

        end_idx = content.find(end_tag, start_idx)
        if end_idx == -1:
            return "", content

        # Extract content between tags
        content_start = start_idx + len(start_tag)
        thinking_content = content[content_start:end_idx].strip()

        # Remove the thinking block from original content
        remaining_content = content[:start_idx] + content[end_idx + len(end_tag):]
        remaining_content = remaining_content.strip()

        return thinking_content, remaining_content

    @staticmethod
    def filter_tags(content: str) -> str:
        """Filter out thinking tags from the response content."""
        if not content:
            return content

        logger.info("🧠 filter_thinking_tags input: %d chars", len(content))

        # Remove all thinking tag pairs
        cleaned_content = content
        start_tag = "<thinking>"
        end_tag = "</thinking>"

        while True:
            start_idx = cleaned_content.find(start_tag)
            if start_idx == -1:
                break

            end_idx = cleaned_content.find(end_tag, start_idx)
            if end_idx == -1:
                break

            # Remove thinking block including any trailing whitespace
            cleaned_content = cleaned_content[:start_idx] + cleaned_content[end_idx + len(end_tag):]

        # Clean up excessive whitespace using shared utilities
        from app.utils.text_processing_utils import TextCleaner
        cleaned_content = TextCleaner.remove_excessive_whitespace(cleaned_content, max_newlines=2)
        cleaned_content = cleaned_content.strip()
        logger.info("🧠 filter_thinking_tags output: %d chars", len(cleaned_content))

        return cleaned_content
