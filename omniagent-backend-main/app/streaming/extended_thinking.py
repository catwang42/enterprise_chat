"""
Custom LLM implementations for extended thinking and specialized API integrations.

This module provides custom ChatModel implementations that extend LangChain's
BaseChatModel to integrate with specialized APIs while maintaining full compatibility
with the LangChain ecosystem.

This module also includes cache management for extended thinking structured outputs,
providing a workaround for LangGraph stripping additional_kwargs from ChatResult->AIMessage conversion.
"""

import logging
import re
import time
from typing import Any, Optional

import requests
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_core.messages.utils import convert_to_openai_messages
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_openai import ChatOpenAI
from pydantic import Field

from app.core.config import app_config
from app.streaming.constants import (
    EXTENDED_THINKING_FALLBACK_MAX_TOKENS,
    EXTENDED_THINKING_IMAGE_BUDGET,
    EXTENDED_THINKING_IMAGE_MAX_TOKENS,
    ENTERPRISEGPT_DEFAULT_ENDPOINT,
    ENTERPRISEGPT_DEFAULT_MAX_TOKENS,
    ENTERPRISEGPT_DEFAULT_TEMPERATURE,
    ENTERPRISEGPT_DEFAULT_THINKING_BUDGET,
)

logger = logging.getLogger(__name__)


# =============================================================================
# EXTENDED THINKING CACHE MANAGEMENT
# =============================================================================

# Global cache for structured outputs
_structured_output_cache: dict[str, dict[str, Any]] = {}

# Cache TTL in seconds (clean up old entries)
CACHE_TTL = 300  # 5 minutes

# Constants for cache management
CACHE_KEY_FIELD = "_extended_thinking_cache_key"
EXTENDED_THINKING_MODEL = "EnterpriseGPTChatAnthropic"


def store_structured_output(cache_key: str, structured_output: Any) -> None:
    """Store a structured output in the global cache."""
    global _structured_output_cache

    # Auto-cleanup before storing new entries to prevent unbounded growth
    if len(_structured_output_cache) > 100:  # Limit cache size
        cleanup_cache()

    _structured_output_cache[cache_key] = {
        "output": structured_output,
        "timestamp": time.time()
    }

    logger.debug(f"🔧 Stored structured output in cache: {cache_key}")


def get_structured_output(cache_key: str) -> Optional[Any]:
    """Retrieve a structured output from the global cache."""
    global _structured_output_cache

    if cache_key in _structured_output_cache:
        entry = _structured_output_cache[cache_key]

        # Check if entry is still valid (not expired)
        if time.time() - entry["timestamp"] < CACHE_TTL:
            logger.debug(f"🔧 Retrieved structured output from cache: {cache_key}")
            return entry["output"]
        # Clean up expired entry
        del _structured_output_cache[cache_key]
        logger.debug(f"🔧 Cleaned up expired cache entry: {cache_key}")

    logger.debug(f"🔧 Cache miss for key: {cache_key}")
    return None


def cleanup_cache() -> None:
    """Clean up expired cache entries."""
    global _structured_output_cache

    current_time = time.time()
    expired_keys = [
        key for key, entry in _structured_output_cache.items()
        if current_time - entry["timestamp"] >= CACHE_TTL
    ]

    for key in expired_keys:
        del _structured_output_cache[key]

    if expired_keys:
        logger.debug(f"🔧 Cleaned up {len(expired_keys)} expired cache entries")


def clear_cache() -> None:
    """Clear all cache entries (useful when switching between extended/non-extended thinking)."""
    global _structured_output_cache

    entry_count = len(_structured_output_cache)
    _structured_output_cache.clear()

    if entry_count > 0:
        logger.info(f"🔧 Cleared all {entry_count} cache entries")
    else:
        logger.debug("🔧 Cache was already empty")


def get_cache_stats() -> dict[str, Any]:
    """Get cache statistics for debugging."""
    global _structured_output_cache

    return {
        "total_entries": len(_structured_output_cache),
        "entries": list(_structured_output_cache.keys())
    }


class CacheManager:
    """
    Unified cache manager for structured output retrieval and legacy content handling.

    This class provides a centralized interface for all cache operations related
    to extended thinking and structured outputs.
    """

    @staticmethod
    def get_cache_key_from_output_data(output_data: Any) -> Optional[str]:
        """Extract cache key from output data additional kwargs."""
        if hasattr(output_data, "additional_kwargs") and CACHE_KEY_FIELD in output_data.additional_kwargs:
            return output_data.additional_kwargs[CACHE_KEY_FIELD]
        return None

    @staticmethod
    def get_cache_key_from_raw_data(raw_data: dict) -> Optional[str]:
        """Extract cache key from raw event data."""
        if "output" not in raw_data:
            return None

        raw_output = raw_data["output"]
        if hasattr(raw_output, "additional_kwargs") and CACHE_KEY_FIELD in raw_output.additional_kwargs:
            return raw_output.additional_kwargs[CACHE_KEY_FIELD]
        return None

    @staticmethod
    def get_structured_output_from_cache_key(cache_key: str) -> Optional[Any]:
        """Retrieve structured output using cache key."""
        if not cache_key:
            return None

        structured_output = get_structured_output(cache_key)
        if structured_output:
            logger.info("🔧 DEBUG: Successfully retrieved structured output from global cache")
        return structured_output

    @staticmethod
    def get_extended_thinking_fallback(event: dict) -> Optional[Any]:
        """Get structured output from extended thinking cache fallback."""
        if EXTENDED_THINKING_MODEL not in str(event.get("name", "")):
            return None

        cache_stats = get_cache_stats()
        if cache_stats["total_entries"] == 0:
            return None

        for cache_key in reversed(cache_stats["entries"]):
            cached_output = get_structured_output(cache_key)
            if cached_output and hasattr(cached_output, "thinking") and hasattr(cached_output, "response"):
                logger.info(f"🔧 DEBUG: Retrieved structured output from cache fallback: {cache_key}")
                return cached_output
        return None

    @staticmethod
    def get_legacy_parsed_content(output_data: Any, raw_data: dict) -> Optional[Any]:
        """Get structured output from legacy parsed content."""
        # Check output_data first
        if hasattr(output_data, "additional_kwargs") and "parsed" in output_data.additional_kwargs:
            logger.info("🔍 DEBUG: Found structured output in output_data.additional_kwargs (legacy)")
            return output_data.additional_kwargs.get("parsed")

        # Check raw_data
        if "output" in raw_data and hasattr(raw_data["output"], "additional_kwargs") and "parsed" in raw_data["output"].additional_kwargs:
            logger.info("🔍 DEBUG: Found structured output in raw output additional_kwargs (legacy)")
            return raw_data["output"].additional_kwargs.get("parsed")

        return None

    @staticmethod
    def retrieve_structured_output_from_cache(event: dict, output_data: Any, raw_data: dict) -> Optional[Any]:
        """Retrieve structured output from various cache sources."""
        # Method 1: Check for cache key in output_data
        cache_key = CacheManager.get_cache_key_from_output_data(output_data)
        if cache_key:
            logger.info(f"🔧 DEBUG: Found cache key in output_data: {cache_key}")
            structured_output = CacheManager.get_structured_output_from_cache_key(cache_key)
            if structured_output:
                return structured_output

        # Method 2: Check raw event data for cache key
        cache_key = CacheManager.get_cache_key_from_raw_data(raw_data)
        if cache_key:
            logger.info(f"🔧 DEBUG: Found cache key in raw output: {cache_key}")
            structured_output = CacheManager.get_structured_output_from_cache_key(cache_key)
            if structured_output:
                logger.info("🔧 DEBUG: Successfully retrieved structured output from global cache (raw output)")
                return structured_output

        # Method 3: Extended thinking fallback for extended thinking models only
        structured_output = CacheManager.get_extended_thinking_fallback(event)
        if structured_output:
            return structured_output

        # Method 4: Legacy fallback for direct parsed content
        return CacheManager.get_legacy_parsed_content(output_data, raw_data)


# =============================================================================
# EXTENDED THINKING CORE FUNCTIONALITY
# =============================================================================


def should_use_extended_thinking(messages: list[BaseMessage], tools: list, system_content: str = None) -> tuple[bool, str, dict]:
    """
    Determine if extended thinking should be used based on input/output token limits.

    CLEAN FALLBACK APPROACH:
    - No content modification
    - Pure detection and fallback logic
    - Clear user feedback about what exceeded limits

    Args:
        messages: List of conversation messages
        tools: List of available tools
        system_content: System prompt content

    Returns:
        Tuple of (use_extended_thinking, reason, token_config)
        token_config contains: {"max_tokens": int, "thinking_budget": int}
    """

    # 🔍 STEP 1: Estimate input token consumption
    message_chars = sum(len(str(msg.content)) for msg in messages)
    tool_chars = len(str(tools)) if tools else 0
    system_chars = len(system_content) if system_content else 0
    estimated_input_tokens = (message_chars + tool_chars + system_chars) // 2  # Rough char-to-token conversion

    # 🖼️ STEP 2: Check for images and adjust token estimates
    has_images = False
    image_count = 0
    image_tokens = 0

    for msg in messages:
        if isinstance(msg, HumanMessage) and isinstance(msg.content, list):
            for item in msg.content:
                if isinstance(item, dict) and item.get("type") == "image_url":
                    has_images = True
                    image_count += 1
                    # Base64 images can be massive - be more aggressive in estimation
                    image_url = item.get("image_url", {}).get("url", "")
                    if "base64," in image_url:
                        # Extract base64 part and estimate tokens more accurately
                        base64_part = image_url.split("base64,")[1] if "base64," in image_url else ""
                        base64_chars = len(base64_part)
                        # Base64 encoding increases size by ~33%, plus image processing overhead
                        estimated_image_tokens = (base64_chars // 3) + 2000  # More realistic estimate
                        image_tokens += max(estimated_image_tokens, 5000)  # Minimum 5K tokens per image
                    else:
                        image_tokens += 5000  # Conservative estimate for URL-based images

    total_estimated_input_tokens = estimated_input_tokens + image_tokens

    # 📊 Log detailed token breakdown for debugging
    logger.info(f"🔢 Token breakdown: messages={message_chars:,} chars (~{estimated_input_tokens:,} tokens), "
                f"tools={tool_chars:,} chars, system={system_chars:,} chars, "
                f"images={image_count} (~{image_tokens:,} tokens), "
                f"total=~{total_estimated_input_tokens:,} tokens")

    # 🚨 STEP 3: Check input token limits
    MAX_INPUT_TOKENS_FOR_EXTENDED_THINKING = 25000  # Conservative limit for extended thinking
    MAX_INPUT_TOKENS_FOR_ANY_REQUEST = 40000  # Absolute maximum that API can handle

    input_exceeds_extended_thinking = total_estimated_input_tokens > MAX_INPUT_TOKENS_FOR_EXTENDED_THINKING
    input_exceeds_api_limit = total_estimated_input_tokens > MAX_INPUT_TOKENS_FOR_ANY_REQUEST

    # 🚨 STEP 4: Check output token limits for extended thinking
    MAX_OUTPUT_TOKENS_FOR_EXTENDED_THINKING = 16000  # Reasonable limit that works reliably
    MIN_THINKING_BUDGET = 8000  # Minimum budget to make extended thinking worthwhile

    # We don't check output limits against defaults - we'll use appropriate limits
    # This check is for cases where we detect the request itself would be too large
    output_exceeds_limit = False  # We'll manage output limits by choosing appropriate values

    # 🔄 STEP 5: Make decision based on input limits
    if input_exceeds_api_limit or input_exceeds_extended_thinking:
        # Input is too large for extended thinking - gracefully fall back to regular processing
        # Since the user confirmed that the same content works fine without extended thinking
        issues = [f"input tokens (~{total_estimated_input_tokens:,})"]
        if has_images:
            issues.append(f"{image_count} image(s) contributing ~{image_tokens:,} tokens")

        severity = "extremely large" if input_exceeds_api_limit else "large"
        full_reason = f"Input is {severity} - automatically disabling extended thinking to ensure successful processing. Analysis will still be thorough."

        if input_exceeds_api_limit:
            logger.warning(f"🚨 Very large input detected (~{total_estimated_input_tokens:,} tokens) - falling back to regular processing")
        else:
            logger.warning(f"🧠 Large input detected (~{total_estimated_input_tokens:,} tokens) - disabling extended thinking")

        # Return fallback configuration (no extended thinking)
        return False, full_reason, {
            "max_tokens": EXTENDED_THINKING_FALLBACK_MAX_TOKENS,  # Safe fallback limit
            "thinking_budget": 0  # No thinking budget
        }

    # ✅ STEP 6: Extended thinking is viable
    if has_images:
        # Use image-optimized but still reasonable limits
        logger.info(f"🖼️ Using extended thinking with image-optimized limits for {image_count} image(s)")
        return True, f"Extended thinking enabled with image optimization ({image_count} images)", {
            "max_tokens": EXTENDED_THINKING_IMAGE_MAX_TOKENS,
            "thinking_budget": EXTENDED_THINKING_IMAGE_BUDGET
        }
    # Use reduced but substantial limits for text-only
    logger.info("📝 Using extended thinking with text-optimized limits")
    return True, "Extended thinking enabled for text analysis", {
        "max_tokens": MAX_OUTPUT_TOKENS_FOR_EXTENDED_THINKING,  # Conservative but functional
        "thinking_budget": MIN_THINKING_BUDGET  # Minimum viable thinking budget
    }


class EnterpriseGPTChatAnthropic(BaseChatModel):
    """ChatAnthropic-compatible wrapper for EnterpriseGPT with Bearer auth and thinking support"""

    # Use Field for proper LangChain serialization
    model: str = Field(default="")
    max_tokens: int = Field(default=ENTERPRISEGPT_DEFAULT_MAX_TOKENS)  # Use constant from config
    temperature: float = Field(default=ENTERPRISEGPT_DEFAULT_TEMPERATURE)  # Required for thinking mode
    thinking_budget: int = Field(default=ENTERPRISEGPT_DEFAULT_THINKING_BUDGET)  # Use constant from config
    endpoint: str = Field(default=ENTERPRISEGPT_DEFAULT_ENDPOINT)  # Default to staging, overridden by app_config
    api_key: str = Field(default="")
    timeout: int = Field(default=180)  # Default timeout for extended thinking requests

    def __init__(self, model: str, thinking_budget: int, max_tokens: int, timeout: int = 180, use_non_tracking_gpt_key: bool = True, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        # Set all the actual values (not Field objects)
        self.api_key = app_config.enterprisegpt_private_api_key_non_tracking if use_non_tracking_gpt_key else app_config.enterprisegpt_private_api_key
        self.model = model
        self.thinking_budget = thinking_budget
        self.max_tokens = max(max_tokens, self.thinking_budget + 1000)
        self.temperature = ENTERPRISEGPT_DEFAULT_TEMPERATURE  # Required for thinking mode
        # Reusable session to prevent HTTP connection leaks
        self._session = requests.Session()
        self.endpoint = f"{app_config.enterprisegpt_private_endpoint}/aws/v1/messages"
        self.timeout = timeout  # Store timeout for API requests
        self._bound_tools = []  # Initialize tools list

        # Track extended thinking state for user feedback
        self._extended_thinking_disabled = False
        self._extended_thinking_disabled_reason = ""

        # Log timeout configuration for debugging
        logger.info(f"🔧 EnterpriseGPTChatAnthropic initialized with model: {model} with non_tracking_flag: {use_non_tracking_gpt_key}")
        logger.info(f"🔧 EnterpriseGPTChatAnthropic initialized with timeout: {timeout} seconds")

    def __del__(self):
        """Cleanup HTTP session to prevent connection leaks."""
        if hasattr(self, "_session") and self._session:
            self._session.close()

    @property
    def _llm_type(self) -> str:
        return "enterprisegpt_chat_anthropic"

    def was_extended_thinking_disabled(self) -> tuple[bool, str]:
        """
        Check if extended thinking was disabled in the last request.

        Returns:
            Tuple of (was_disabled, reason)
        """
        return self._extended_thinking_disabled, self._extended_thinking_disabled_reason

    def get_num_tokens(self, text: str) -> int:
        """Get the number of tokens in text using improved estimation"""
        # Try to use LangChain's token counting utilities if available
        try:
            from langchain_core.language_models.chat_models import (
                count_tokens_approximately,
            )
            return count_tokens_approximately(text)
        except ImportError:
            # Fallback: Improved approximation based on text characteristics
            # Account for whitespace, punctuation, and word boundaries more accurately

            # Split on word boundaries using string operations
            words = text.split()
            # Count punctuation characters
            punctuation_count = sum(1 for c in text if not c.isalnum() and not c.isspace())

            # Estimate: ~1.3 tokens per word + punctuation tokens + some overhead
            estimated_tokens = int(len(words) * 1.3) + punctuation_count + (len(text) // 100)
            return max(1, estimated_tokens)  # Ensure at least 1 token

    def _is_thinking_message(self, content: str) -> bool:
        """
        Enhanced check if an assistant message has thinking block format or thinking-like content.
        Now more flexible to preserve valuable reasoning content.
        """
        if not content or not isinstance(content, str):
            return False

        # Primary check: explicit thinking block markers used by the API
        explicit_thinking_patterns = [
            r"<thinking>",  # Standard thinking block
            r"\[THINKING_BLOCK\]",  # Our storage format
            r'"type":\s*"thinking"',  # API JSON format
            r'"thinking":\s*"'  # Thinking content in API response
        ]

        # Check for explicit thinking markers first - use simple string checks where possible
        content_lower = content.lower()
        simple_markers = ["<thinking>", "[thinking_block]", '"type": "thinking"', '"thinking":']
        has_simple_marker = any(marker in content_lower for marker in simple_markers)

        if has_simple_marker:
            return True

        # Fall back to regex for complex patterns if needed
        has_explicit_thinking = any(re.search(pattern, content, re.IGNORECASE) for pattern in explicit_thinking_patterns)

        if has_explicit_thinking:
            return True

        # Secondary check: reasoning patterns that indicate thinking-like content
        # These suggest the message contains valuable reasoning that should be preserved
        reasoning_patterns = [
            r"\b(?:let me think|i need to|i should|i\'ll|let me)\b",  # Planning language
            r"\b(?:first|second|third|next|then|finally)\b",  # Sequential thinking
            r"\b(?:because|since|therefore|thus|so)\b",  # Causal reasoning
            r"\b(?:however|but|although|while|whereas)\b",  # Contrasting thoughts
            r"\b(?:analyze|consider|evaluate|assess|examine)\b",  # Analytical thinking
            r"\b(?:strategy|approach|method|technique|solution)\b",  # Problem-solving
            r"\b(?:seems like|appears|likely|probably|might)\b"  # Uncertainty/reasoning
        ]

        # Count reasoning indicators
        reasoning_score = sum(1 for pattern in reasoning_patterns
                            if re.search(pattern, content, re.IGNORECASE))

        # If message is substantial and has multiple reasoning indicators, treat as thinking-like
        is_substantial = len(content.strip()) > 50  # Must be substantial content
        has_reasoning = reasoning_score >= 2  # Multiple reasoning patterns

        if is_substantial and has_reasoning:
            return True

        # If we get here, it's likely not thinking content
        return False

    def bind_tools(self, tools: list[dict], **_kwargs: Any) -> "EnterpriseGPTChatAnthropic":
        """Bind tools to the model for tool calling with runtime availability validation"""
        # Convert tools to OpenAI format using built-in LangChain utility
        bound_tools = []
        tool_names = []

        for tool in tools:
            if hasattr(tool, "__name__"):  # Python function
                bound_tools.append(convert_to_openai_tool(tool))
                tool_names.append(tool.__name__)
            elif hasattr(tool, "name"):  # Tool object with name
                bound_tools.append(convert_to_openai_tool(tool))
                tool_names.append(tool.name)
            elif isinstance(tool, dict):  # Already formatted tool
                bound_tools.append(tool)
                tool_names.append(tool.get("function", {}).get("name", "unknown"))
            else:  # Pydantic model or other
                bound_tools.append(convert_to_openai_tool(tool))
                tool_names.append(getattr(tool, "name", "unknown"))

        # Create new instance with tools bound
        new_instance = self.__class__(
            model=self.model,
            thinking_budget=self.thinking_budget,
            max_tokens=self.max_tokens,
            timeout=self.timeout
        )
        new_instance._bound_tools = bound_tools
        new_instance._available_tool_names = tool_names  # Track for validation

        logger.info("🔧 Bound %d tools to LLM: %s", len(bound_tools), tool_names)
        return new_instance

    def _stream(self, messages: list[BaseMessage], stop: Optional[list[str]] = None, **_kwargs: Any):
        """Stream implementation that yields ChatGenerationChunk objects"""
        # For now, fall back to non-streaming and yield the result as chunks
        result = self._generate(messages, stop, **_kwargs)
        for generation in result.generations:
            # Create message chunk with proper tool calls support
            message_chunk = AIMessageChunk(
                content=generation.message.content,
                tool_calls=getattr(generation.message, "tool_calls", [])
            )
            chunk = ChatGenerationChunk(message=message_chunk)
            yield chunk

    def _generate(self, messages: list[BaseMessage], stop: Optional[list[str]] = None, **_kwargs: Any) -> ChatResult:
        """Generate response using EnterpriseGPT API with thinking support and tool calling"""
        # Use built-in LangChain message conversion utility
        # Convert to OpenAI format first, then adapt to Anthropic format
        openai_messages = convert_to_openai_messages(messages)

        # Convert OpenAI format to Anthropic format (roles are compatible)
        anthropic_messages = []
        system_content = None  # Extract system message for top-level parameter
        current_user_message = None  # Track the most recent user message

        for msg in openai_messages:
            if msg["role"] in ["user", "assistant", "system", "tool"]:  # 🔧 ADD "tool" role support
                role = msg["role"]

                # 🔧 CRITICAL FIX: Extract system messages for top-level system parameter
                # Anthropic API expects system content as top-level parameter, not in messages array
                if msg["role"] == "system":
                    system_content = str(msg["content"])
                    continue  # Don't add to messages array

                # 🔧 Handle tool messages specially - convert to user messages with tool context
                if msg["role"] == "tool":
                    # Format tool result as user message so the agent can see it
                    tool_name = msg.get("name", "unknown_tool")
                    tool_content = str(msg["content"])
                    # 🔧 CRITICAL FIX: Make it crystal clear that tool execution is COMPLETE
                    # and the agent should provide a final response, not call the tool again
                    content = f"✅ TOOL EXECUTION COMPLETED ✅\n\nTool: {tool_name}\nResult: {tool_content}\n\n🎯 IMPORTANT: The tool has finished executing successfully. You now have the data you need. Please provide your final response to the user based on this result. Do NOT call the tool again - it has already been executed."
                    role = "user"  # Present tool results as user input
                else:
                    # Regular message processing
                    content = str(msg["content"])

                    # ENHANCED: If this is an AI message with incomplete tool context,
                    # add helpful context for the API call without contaminating storage
                    if role == "assistant" and content and "tool calls" in msg:
                        # Check if this assistant message had tool calls but they were cleaned
                        # This helps provide context when messages come from the clean checkpointer
                        original_tool_calls = msg.get("tool_calls", [])
                        if not original_tool_calls and "tool_calls" in str(msg):
                            # This suggests tool calls were removed, add context
                            content = f"{content}\n(Note: Some tool executions were interrupted)"

                # Track the most recent user message to ensure we always have at least one message
                if role == "user":
                    current_user_message = {"role": role, "content": content}

                # Handle thinking mode transition: When thinking is enabled, assistant messages
                # from conversation history must be transformed to be compatible with the API
                if role == "assistant" and not self._is_thinking_message(content):
                    # Only filter out truly empty or problematic messages
                    if not content or len(content.strip()) < 5:
                        logger.warning("🧠 Filtering empty/minimal assistant message to avoid API validation error")
                        continue

                    # ENHANCED: Detect if this is a tool-related message that needs special handling
                    if "was attempting to use tools:" in content or "[Note: Tool calls for" in content:
                        # This is already a context-preserved message, just convert role
                        role = "user"
                    else:
                        # For substantial content, transform to user role to preserve context
                        preserved_content = f"Previous response context: {content}"
                        role = "user"  # Present as user context so the API accepts it
                        content = preserved_content

                anthropic_messages.append({"role": role, "content": content})
            else:
                # Log unsupported message types for debugging
                logger.warning(f"🚨 Unsupported message role: {msg.get('role', 'unknown')} - message will be ignored!")

        # Ensure we always have at least one message for the API
        if not anthropic_messages and current_user_message:
            logger.warning("🔧 All messages were filtered out, adding back the most recent user message")
            anthropic_messages = [current_user_message]
        elif not anthropic_messages:
            # Fallback: create a minimal user message if we have nothing
            logger.warning("🔧 No messages available, creating minimal user message")
            anthropic_messages = [{"role": "user", "content": "Please help me with my request."}]

        # 🧠 SMART EXTENDED THINKING: Check if we should use extended thinking and get appropriate limits
        use_extended_thinking, reason, token_config = should_use_extended_thinking(
            messages,
            self._bound_tools if hasattr(self, "_bound_tools") else [],
            system_content
        )

        # Use the dynamically determined token limits
        max_tokens = token_config["max_tokens"]
        thinking_budget = token_config["thinking_budget"]

        # Note: We no longer reject requests entirely since the same content works fine without extended thinking

        if use_extended_thinking:
            logger.info(f"🧠 Using extended thinking: {reason}")
            logger.info(f"🔢 Token limits: max_tokens={max_tokens}, thinking_budget={thinking_budget}")
            # Reset tracking flags
            self._extended_thinking_disabled = False
            self._extended_thinking_disabled_reason = ""
            # Create request payload with extended thinking
            payload = {
                "model": self.model,
                "max_tokens": max_tokens,
                "thinking": {
                    "type": "enabled",
                    "budget_tokens": min(thinking_budget, max_tokens - 1000)  # Ensure budget < max_tokens
                },
                "messages": anthropic_messages,
                "temperature": self.temperature
            }
        else:
            logger.warning(f"🧠 Disabling extended thinking: {reason}")
            logger.info(f"🔢 Using fallback token limit: {max_tokens}")
            # Set tracking flags for user feedback
            self._extended_thinking_disabled = True
            self._extended_thinking_disabled_reason = reason
            # Create request payload without extended thinking (fallback mode)
            payload = {
                "model": self.model,
                "max_tokens": max_tokens,  # Use dynamically determined fallback limit
                "messages": anthropic_messages,
                "temperature": self.temperature
            }

        # 🔧 CRITICAL FIX: Add system content as top-level parameter (not in messages)
        # This matches the Anthropic API format and prevents ValidationException
        if system_content:
            payload["system"] = system_content

        # Add tools if bound
        if hasattr(self, "_bound_tools") and self._bound_tools:
            # Convert OpenAI format tools to Anthropic format
            anthropic_tools = []
            for tool in self._bound_tools:
                anthropic_tool = {
                    "name": tool["function"]["name"],
                    "description": tool["function"]["description"],
                    "input_schema": tool["function"]["parameters"]
                }
                anthropic_tools.append(anthropic_tool)

            payload["tools"] = anthropic_tools

            # Log tool information for debugging
            tool_names = [t["name"] for t in anthropic_tools]
            logger.debug("🔧 Including %d tools in API request: %s", len(anthropic_tools), tool_names)

        # Use Bearer auth (exactly like working curl)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        }

        # 🔧 CRITICAL FIX: Enhance system content with explicit tool termination instructions
        if system_content:
            termination_instructions = """

🔧 CRITICAL TOOL EXECUTION RULES:
1. When you see "✅ TOOL EXECUTION COMPLETED ✅" - the tool has already been executed successfully
2. DO NOT call the same tool again - you already have the result
3. Use the provided tool result to give your final response to the user
4. Only call a tool if you genuinely need NEW information that you don't already have
5. If you have all the information needed to answer the user's question, provide your final response immediately

Remember: Tool results marked as "COMPLETED" mean the tool has already been executed. Calling it again creates an infinite loop."""

            system_content = system_content + termination_instructions

        # Add detailed debugging for API calls
        logger.debug("🔧 Making API request to %s", self.endpoint)
        logger.debug("🔧 Payload size: %d characters", len(str(payload)))
        logger.debug("🔧 Number of messages: %d", len(payload.get("messages", [])))
        logger.debug("🔧 Number of tools: %d", len(payload.get("tools", [])))
        logger.debug("🔧 System content present: %s", bool(system_content))
        logger.debug("🔧 Using timeout: %d seconds for extended thinking request", self.timeout)

        response = self._session.post(self.endpoint, headers=headers, json=payload, timeout=self.timeout)

        # Enhanced error handling with detailed logging.
        # Do not log response.headers or the raw payload - they contain API keys / bearer tokens.
        if response.status_code != 200:
            logger.error("❌ API request failed with status %d", response.status_code)
            logger.error(
                "❌ Response content-type: %s",
                response.headers.get("content-type", "<unknown>"),
            )
            logger.error("❌ Response body preview: %s", response.text[:500])
            logger.error(
                "❌ Request payload summary: messages=%d, tools=%d",
                len(payload.get("messages", [])),
                len(payload.get("tools", [])),
            )

        response.raise_for_status()
        result = response.json()

        # Extract content and tool calls from response
        content_parts = result.get("content", [])
        full_content = ""
        thinking_content = ""
        tool_calls = []

        for part in content_parts:
            if part.get("type") == "thinking":
                # Extract and store thinking content for frontend
                thinking_content = part.get("thinking", "")
                logger.info("🧠 Thinking: %s...", thinking_content[:100])
            elif part.get("type") == "text":
                full_content += part.get("text", "")
            elif part.get("type") == "tool_use":
                # Convert Anthropic tool call to LangChain format
                tool_call = {
                    "name": part.get("name"),
                    "args": part.get("input", {}),
                    "id": part.get("id"),
                    "type": "tool_call"
                }
                tool_calls.append(tool_call)

        # 🔧 CRITICAL FIX: Store thinking content in additional_kwargs for frontend consumption
        additional_kwargs = {}
        if thinking_content:
            # Format as structured output compatible with our streaming logic
            from app.agents.structured_response import StructuredAgentResponse
            structured_response = StructuredAgentResponse(
                thinking=thinking_content,
                response=full_content,
                metadata="Extended thinking response"
            )
            additional_kwargs = {
                "parsed": structured_response,
                "is_structured_output": True
            }
            logger.info("🔧 Extended thinking: Stored thinking (%d chars) and response (%d chars) in additional_kwargs",
                       len(thinking_content), len(full_content))

        # Create AIMessage with content, tool calls, and thinking in additional_kwargs
        ai_message = AIMessage(
            content=full_content,
            tool_calls=tool_calls,
            additional_kwargs=additional_kwargs
        )

        # 🔧 DEBUG: Verify the AIMessage was created correctly
        logger.info(f"🔧 DEBUG: Created AIMessage with additional_kwargs keys: {list(ai_message.additional_kwargs.keys())}")
        if "parsed" in ai_message.additional_kwargs:
            parsed = ai_message.additional_kwargs["parsed"]
            logger.info(f"🔧 DEBUG: AIMessage contains parsed thinking ({len(parsed.thinking)} chars) and response ({len(parsed.response)} chars)")

        # 🔧 CRITICAL FIX: Store structured output in global cache for event processor
        # Since LangGraph strips additional_kwargs from ChatResult->AIMessage conversion,
        # we need to store the structured output where the event processor can find it
        if "parsed" in ai_message.additional_kwargs:
            # Store using a more unique identifier that includes timestamp to avoid collisions
            import time
            timestamp = int(time.time() * 1000)  # milliseconds for uniqueness
            cache_key = f"extended_thinking_{hash(full_content)}_{len(full_content)}_{timestamp}"

            # Store in the global cache that the event processor can access
            store_structured_output(cache_key, ai_message.additional_kwargs["parsed"])
            logger.info(f"🔧 DEBUG: Stored structured output in global cache with key: {cache_key}")

            # Store the cache key in the AIMessage for retrieval
            ai_message.additional_kwargs["_extended_thinking_cache_key"] = cache_key

        generation = ChatGeneration(message=ai_message)
        result = ChatResult(generations=[generation])

        # 🔧 DEBUG: Verify the ChatResult preserves the data
        result_message = result.generations[0].message
        logger.info(f"🔧 DEBUG: ChatResult message additional_kwargs keys: {list(result_message.additional_kwargs.keys())}")

        return result
