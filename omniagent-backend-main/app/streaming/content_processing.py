"""
Content processing utilities for streaming operations.

This module provides minimal content processing for:
- S3 URL detection and HTML transformation
- Thinking tag filtering from streamed content
- Visualization content management
- Structured output handling for extended thinking

Simplified from 1105 lines to focus only on essential transformations.
"""

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# Constants
S3_KEYWORDS = ["s3", "amazonaws", "plot saved to", ".png", ".jpg"]
S3_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
CONTENT_PREVIEW_LENGTH = 5000

# Import dependencies
try:
    from app.utils.input_parser_utils import process_plot_text
except ImportError:
    process_plot_text = None


class StreamingThinkingParser:
    """Handles parsing of thinking blocks from streaming content."""

    THINKING_START_TAG = "<thinking>"
    THINKING_END_TAG = "</thinking>"

    @staticmethod
    def has_thinking_tags(content: str) -> bool:
        """Check if content contains thinking tags."""
        if not content:
            return False
        return StreamingThinkingParser.THINKING_START_TAG in content.lower()

    @staticmethod
    def extract_thinking_from_stream(content: str) -> tuple[str | None, str]:
        """
        Extract thinking block and remaining content from streaming response.

        Returns:
            Tuple of (thinking_content, remaining_content)
            - thinking_content: Content between <thinking> tags, or None if not found
            - remaining_content: Content after </thinking> tag, or original if no tags
        """
        if not content:
            return None, content

        content_lower = content.lower()
        start_tag_lower = StreamingThinkingParser.THINKING_START_TAG
        end_tag_lower = StreamingThinkingParser.THINKING_END_TAG

        start_idx = content_lower.find(start_tag_lower)
        if start_idx == -1:
            return None, content

        # Find the end tag
        end_idx = content_lower.find(end_tag_lower, start_idx)
        if end_idx == -1:
            # Incomplete thinking block - return None for now, will be processed when complete
            return None, content

        # Extract thinking content (between tags) - use ORIGINAL content, not lowercased
        thinking_start = start_idx + len(start_tag_lower)
        thinking_content = content[thinking_start:end_idx].strip()

        # Safety: Remove any thinking tags that might be in the content itself
        thinking_content = re.sub(r"</?thinking>", "", thinking_content, flags=re.IGNORECASE)
        thinking_content = thinking_content.strip()

        # Extract remaining content (after end tag)
        remaining_start = end_idx + len(end_tag_lower)
        remaining_content = content[remaining_start:].strip()

        # Also remove any thinking tags from remaining content
        remaining_content = re.sub(r"</?thinking>", "", remaining_content, flags=re.IGNORECASE)
        remaining_content = remaining_content.strip()

        logger.info("Extracted thinking block: %d chars, remaining: %d chars",
                   len(thinking_content), len(remaining_content))

        # Debug: Check if extraction worked correctly
        if "<thinking>" in thinking_content.lower() or "</thinking>" in thinking_content.lower():
            logger.warning("⚠️  Thinking tags still present in extracted content after cleaning")

        return thinking_content, remaining_content

    @staticmethod
    def split_thinking_and_response(content: str) -> tuple[str, str]:
        """
        Split content into thinking and response parts.

        Returns:
            Tuple of (thinking, response)
        """
        thinking, response = StreamingThinkingParser.extract_thinking_from_stream(content)
        return thinking or "", response


class ContentProcessor:
    """
    Minimal content processor for S3 URLs and thinking tag filtering.

    This class handles only essential transformations:
    - S3 URL detection and HTML conversion
    - Thinking tag filtering
    - Content previews for logging
    """

    # S3 URL detection constants
    S3_KEYWORDS = S3_KEYWORDS
    S3_IMAGE_EXTENSIONS = S3_IMAGE_EXTENSIONS

    @staticmethod
    def normalize_gpt5_markdown(content: str, model_name: str) -> str:
        """
        Normalize markdown formatting issues specific to GPT-5/O-series models.
        
        GPT-5 tends to generate inline lists without proper newlines:
        "field1: TYPE- field2: TYPE-" instead of "- field1: TYPE\n- field2: TYPE"
        
        This fixes the formatting ONCE on the backend before sending to frontend.
        """
        # Only apply to GPT-5, O3, O3-mini models
        if not any(model in model_name.lower() for model in ["gpt-5", "o3", "o3-mini"]):
            return content

        # Pattern: Detect inline schema lists
        # Example: "field_name: TYPE- another_field: TYPE-"
        # Convert to: "- field_name: TYPE\n- another_field: TYPE"

        # Detect if this looks like a schema/list response
        # Pattern: multiple occurrences of "word: UPPERCASE- word: UPPERCASE"
        inline_list_pattern = r"([a-z_][a-z0-9_]*:\s*[A-Z][A-Z0-9_]*)-\s+"
        matches = list(re.finditer(inline_list_pattern, content, re.IGNORECASE))

        # If we have 3+ matches, it's likely an inline list that needs fixing
        if len(matches) >= 3:
            logger.info(f"🔧 GPT-5 inline list detected ({len(matches)} items) - normalizing markdown")

            # Replace "TYPE- " with "TYPE\n- "
            # This converts inline lists to proper markdown
            normalized = re.sub(
                r"([A-Z][A-Z0-9_]*)-\s+",
                r"\1\n- ",
                content
            )

            # Clean up any "Schema: table- " to "Schema: table\n\n- "
            normalized = re.sub(
                r"(Schema[^:]*:)\s*([a-z_][a-z0-9_.]*)-\s+",
                r"\1 \2\n\n- ",
                normalized,
                flags=re.IGNORECASE
            )

            # Add leading dash if first item doesn't have one
            if normalized and not normalized.strip().startswith("-"):
                # Find first field pattern and add dash
                first_field_match = re.search(r"^(.*?)(- )?([a-z_][a-z0-9_]*:\s*[A-Z])", normalized, re.IGNORECASE | re.MULTILINE)
                if first_field_match and not first_field_match.group(2):
                    # Insert dash before first field
                    prefix = first_field_match.group(1)
                    field = first_field_match.group(3)
                    normalized = normalized.replace(prefix + field, prefix + "\n- " + field, 1)

            logger.info(f"🔧 Normalized content: {len(normalized)} chars")
            return normalized

        return content

    @classmethod
    def has_s3_content(cls, content: str) -> bool:
        """Check if content contains S3 URLs using shared utilities."""
        from app.utils.text_processing_utils import URLDetector

        return URLDetector.has_s3_url(content, image_only=True, extensions=cls.S3_IMAGE_EXTENSIONS)

    @classmethod
    def has_s3_keywords(cls, content: str) -> bool:
        """Check if content contains S3-related keywords."""
        if not content:
            return False
        return any(keyword in content.lower() for keyword in cls.S3_KEYWORDS)

    @staticmethod
    def process_s3_content(text_content: str, state: Any | None = None) -> str | None:
        """
        Process text content that may contain S3 URLs.

        Args:
            text_content: The content to process
            state: Optional state object for visualization flow control

        Returns:
            Processed content, or None if content should be blocked
        """
        if not text_content:
            return text_content

        # Check for complete S3 URLs
        has_s3_urls = ContentProcessor.has_s3_content(text_content)

        # Process S3 URLs if found
        if has_s3_urls:
            logger.info("🎨 SUCCESS: Detected S3 URL - processing to HTML")
            if process_plot_text:
                try:
                    # For non-streaming (visualization complete), wait briefly for S3 file to be ready
                    # This handles cases where the tool upload is still in progress
                    import time

                    # Quick check: try a few times with small delays if file isn't immediately ready
                    max_retries = 3
                    for attempt in range(max_retries):
                        try:
                            processed = process_plot_text(text_content)
                            if processed and len(processed) > len(text_content):  # Successfully transformed
                                logger.info("🎨 S3 URL processing successful: %d chars", len(processed))
                                return processed
                        except Exception as e:
                            if attempt < max_retries - 1:
                                logger.debug(f"S3 processing attempt {attempt + 1} failed, retrying: {e}")
                                time.sleep(0.5)  # Brief wait before retry
                            else:
                                raise

                    # If all retries failed, return original text
                    logger.warning("❌ S3 URL processing failed after retries, returning original URL")
                    return text_content
                except Exception as e:
                    logger.exception("❌ Error processing S3 URLs: %s", e)
                    return text_content

        return text_content

    @staticmethod
    def generate_content_preview(user_content: Any) -> str:
        """Generate a safe content preview for logging purposes."""
        if isinstance(user_content, str):
            return user_content[:CONTENT_PREVIEW_LENGTH]
        if isinstance(user_content, list):
            # Extract text preview from multimodal content
            text_parts = []
            for item in user_content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text_parts.append(item.get("text", ""))
                elif isinstance(item, str):
                    text_parts.append(item)

            combined_text = " ".join(text_parts)
            return combined_text[:CONTENT_PREVIEW_LENGTH] if combined_text else "[Multimodal content]"
        return str(user_content)[:CONTENT_PREVIEW_LENGTH]

    @staticmethod
    def filter_thinking_tags(content: str, state: Any | None = None) -> str:
        """
        Filter out thinking tags from streaming content.

        This prevents raw <thinking> tags from being sent to the frontend,
        as thinking content is handled separately.

        Args:
            content: Content to filter
            state: Optional state for tracking thinking tag positions

        Returns:
            Content with thinking tags removed (or empty string if only tags)
        """
        if not content:
            return content

        content_lower = content.lower()

        # === STRICT VALIDATION: ANY thinking tag means this content is thinking-related ===
        has_any_thinking_tag = (
            "<thinking>" in content_lower or
            "</thinking>" in content_lower or
            "<thinking" in content_lower or  # Partial opening tag
            "/thinking>" in content_lower     # Partial closing tag
        )

        if has_any_thinking_tag:
            logger.warning(f"🚨 FILTER: Thinking tags detected in content, filtering out: {content[:100]}")

            # If we have complete thinking block, extract remaining content
            if "<thinking>" in content_lower and "</thinking>" in content_lower:
                _, remaining = StreamingThinkingParser.extract_thinking_from_stream(content)
                if remaining and "<thinking" not in remaining.lower() and "/thinking>" not in remaining.lower():
                    logger.debug(f"Extracted remaining content after thinking block: {len(remaining)} chars")
                    return remaining

            # Otherwise, this chunk is part of thinking - return empty to block it
            logger.debug("Blocking content that contains thinking tags")
            return ""

        # If state exists, check if thinking tags are not currently active
        if state and hasattr(state, "thinking_active") and not state.thinking_active:
            # Outside thinking blocks, check for any leaked tags
            if StreamingThinkingParser.has_thinking_tags(content):
                logger.error(f"🚨 CRITICAL: Thinking tags found in regular content: {content[:200]}")
                _, remaining = StreamingThinkingParser.extract_thinking_from_stream(content)
                return remaining if remaining else ""

        return content

    @classmethod
    def handle_s3_safety_net(cls, accumulated_content: str, state: Any) -> str | None:
        """
        Handle S3 safety net processing for final response.

        Args:
            accumulated_content: Content accumulated during streaming
            state: Event stream state

        Returns:
            JSON event string if safety net processing needed, None otherwise
        """
        if not cls.has_s3_content(accumulated_content):
            return None

        return cls._process_safety_net_s3_urls(accumulated_content, state)

    @classmethod
    def _process_safety_net_s3_urls(cls, accumulated_content: str, state: Any) -> str:
        """Process S3 URLs in safety net."""
        logger.warning(f"🚨 SAFETY NET: Found unprocessed S3 URL: {accumulated_content[:100]}...")
        safety_processed = cls.process_s3_content(accumulated_content)
        logger.info(f"🎨 SAFETY NET: Processed missed S3 URLs: {safety_processed[:200]}...")

        # Import here to avoid circular dependency
        try:
            from .events import EventFactory
            token_count = getattr(state, "current_response_token_count", None)

            cumulative_token_count = None
            summarization_count = None

            try:
                from app.storage.conversation_service import ConversationService
                cumulative_token_count = ConversationService.calculate_total_context_tokens(
                    session_id=state.thread_id,
                    model_name=state.model_name,
                    system_prompt=state.system_prompt,
                    tools=state.tools
                )

                summarization_count = ConversationService.get_summarization_count(state.thread_id)

            except Exception as e:
                logger.warning(f"Failed to get token metadata: {e}")

            final_event = EventFactory.create_final_response_event(
                safety_processed, state.thread_id, token_count, cumulative_token_count,
                summarization_count
            )
            return EventFactory.create_json_event(final_event)
        except ImportError:
            logger.error("Could not import EventFactory for safety net processing")
            return None

    @staticmethod
    def log_s3_debug_info(accumulated_content: str, final_response: str) -> None:
        """Log S3 debugging information."""
        logger.info("🔍 FINAL DEBUG: Checking final response for missed S3 URLs")
        logger.info(f"🔍 accumulated_content length: {len(accumulated_content)}, contains S3: {'amazonaws' in accumulated_content.lower()}")
        logger.info(f"🔍 final_response length: {len(final_response)}, contains S3: {'amazonaws' in final_response.lower()}")

    @staticmethod
    def has_processed_s3_content(final_response: str, accumulated_content: str) -> bool:
        """Check if final response has processed S3 content."""
        from .constants import StreamingConfig
        return (final_response != accumulated_content and
                any(indicator in final_response for indicator in StreamingConfig.S3_INDICATORS))


class StructuredOutputHandler:
    """Handles structured output processing and repair for extended thinking."""

    REPAIR_INSTRUCTION = """
CRITICAL: You must respond with EXACTLY this JSON structure, with no additional text before or after:

{
  "thinking": "Your internal reasoning and planning process here",
  "response": "Your final answer to the user here"
}

IMPORTANT REQUIREMENTS:
- Do not include any text outside of this JSON structure
- Do not add explanations, comments, or any other content before or after the JSON
- Ensure the JSON is COMPLETE - do not truncate the response field
- Both "thinking" and "response" fields must be properly closed with quotes and braces
- If your response is long, prioritize completing the JSON structure over including all details
"""

    @staticmethod
    def extract_json_from_content(content: str) -> dict[str, str] | None:
        """Extract and parse JSON content from model response using bracket-matching and regex fallback."""
        import re

        # Find first opening brace
        start_idx = content.find("{")
        if start_idx == -1:
            return None

        # Track bracket depth to find matching closing brace
        bracket_depth = 0
        in_string = False
        escape_next = False

        for i in range(start_idx, len(content)):
            char = content[i]

            # Handle string escaping
            if escape_next:
                escape_next = False
                continue

            if char == "\\":
                escape_next = True
                continue

            # Track if we're inside a string
            if char == '"':
                in_string = not in_string
                continue

            # Only count brackets outside of strings
            if not in_string:
                if char == "{":
                    bracket_depth += 1
                elif char == "}":
                    bracket_depth -= 1
                    if bracket_depth == 0:
                        # Found matching closing brace
                        json_str = content[start_idx:i+1]
                        try:
                            parsed_json = json.loads(json_str)
                            if "thinking" in parsed_json and "response" in parsed_json:
                                return parsed_json
                        except json.JSONDecodeError:
                            pass
                        break

        # Fallback for incomplete/truncated JSON (handles Claude-4-sonnet EOF errors)
        logger.info("🔧 JSON bracket matching failed, attempting regex extraction for incomplete JSON")

        try:
            # Pattern to extract thinking value (handles incomplete responses)
            thinking_match = re.search(r'"thinking"\s*:\s*"((?:[^"\\]|\\.)*)"', content, re.DOTALL)
            # Pattern to extract response value (may be incomplete)
            response_match = re.search(r'"response"\s*:\s*"((?:[^"\\]|\\.)*)', content, re.DOTALL)

            if thinking_match and response_match:
                thinking_value = thinking_match.group(1)
                response_value = response_match.group(1)

                # Unescape JSON string escapes
                thinking_value = thinking_value.replace(r'\"', '"').replace(r"\\", "\\").replace(r"\n", "\n")
                response_value = response_value.replace(r'\"', '"').replace(r"\\", "\\").replace(r"\n", "\n")

                # If response value ends mid-sentence (no closing quote), try to complete it gracefully
                if not response_value.endswith('"'):
                    logger.info("🔧 Response field appears truncated, using partial content")
                    response_value = response_value.rstrip('",}] \n')

                logger.info("🔧 Successfully extracted thinking (%d chars) and response (%d chars) from incomplete JSON",
                           len(thinking_value), len(response_value))

                return {
                    "thinking": thinking_value,
                    "response": response_value
                }
        except Exception as regex_error:
            logger.warning("🔧 Regex extraction also failed: %s", regex_error)

        return None

    @staticmethod
    def attempt_structured_output_repair(model: Any, messages: list[Any], *, is_google_model: bool, original_error: Exception) -> Any:
        """Attempt to repair malformed JSON from structured output."""
        from langchain_core.messages import SystemMessage

        # Detect error type for better logging
        error_str = str(original_error).lower()
        if "eof while parsing" in error_str:
            error_type = "EOF/Truncation"
            logger.info("🔧 Detected EOF/truncation error - JSON was cut off mid-stream")
        elif "trailing characters" in error_str:
            error_type = "Trailing characters"
            logger.info("🔧 Detected trailing characters error - JSON has extra content after valid structure")
        else:
            error_type = "Unknown"
            logger.info("🔧 Detected unknown JSON parsing error: %s", error_str[:100])

        logger.info("🔧 Attempting structured output repair for %s error", error_type)
        repair_messages = [SystemMessage(content=StructuredOutputHandler.REPAIR_INSTRUCTION), *messages]

        try:
            response = model.invoke(repair_messages)

            if hasattr(response, "thinking") and hasattr(response, "response"):
                logger.info("✅ Repair successful - got properly structured response")
                return response

            content = str(response.content) if hasattr(response, "content") else str(response)
            parsed_json = StructuredOutputHandler.extract_json_from_content(content)

            if parsed_json:
                from app.agents.structured_response import StructuredAgentResponse
                repaired_response = StructuredAgentResponse(
                    thinking=parsed_json["thinking"],
                    response=parsed_json["response"]
                )
                logger.info("✅ Successfully repaired malformed JSON manually using %s strategy",
                           "regex extraction" if error_type == "EOF/Truncation" else "bracket matching")
                return repaired_response

            error_msg = f"Could not repair structured output after {error_type} error"
            raise ValueError(error_msg)

        except Exception:
            logger.exception("❌ Repair attempt failed for %s error", error_type)
            raise

    @staticmethod
    def convert_structured_response_to_ai_message(response: Any) -> Any:
        """Convert structured response to AIMessage for LangGraph compatibility."""
        from langchain_core.messages import AIMessage

        logger.info("Processing structured response - thinking: %d chars, response: %d chars",
                   len(response.thinking), len(response.response))

        ai_message = AIMessage(content=response.response)
        ai_message.additional_kwargs = {
            "structured_thinking": response.thinking,
            "structured_response": response.response,
            "is_structured_output": True
        }

        logger.info("Converted StructuredAgentResponse to AIMessage for LangGraph compatibility")
        return ai_message
