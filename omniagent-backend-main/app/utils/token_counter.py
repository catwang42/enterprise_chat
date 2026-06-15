"""
Provider-specific token counting for LLM models.

This module provides accurate token counting for different LLM providers:
- OpenAI: Uses tiktoken library for precise counting
- Anthropic: Uses Anthropic SDK's count_tokens() method
- Others: Falls back to character-based estimation
"""

import json
import logging

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)

logger = logging.getLogger(__name__)


def _detect_provider(model_name: str) -> str:
    """
    Detect the provider from the model name.

    Args:
        model_name: The model identifier

    Returns:
        Provider name: "anthropic", "openai", "google", "azure_ai", or "unknown"
    """
    model_lower = model_name.lower()

    if "anthropic" in model_lower or "claude" in model_lower:
        return "anthropic"
    if "gpt" in model_lower or "o1" in model_lower or "o3" in model_lower:
        return "openai"
    if "gemini" in model_lower or "google" in model_lower:
        return "google"
    if "azure" in model_lower or "deepseek" in model_lower:
        return "azure_ai"
    return "unknown"


def _estimate_image_tokens(image_content: dict) -> int:
    """
    Estimate tokens for image content.

    Args:
        image_content: Dictionary with image data

    Returns:
        Estimated token count
    """
    # Base64 images: estimate based on string length
    if "image_url" in image_content:
        url = image_content.get("image_url", {})
        if isinstance(url, dict):
            url_str = url.get("url", "")
        else:
            url_str = str(url)

        if url_str.startswith("data:image"):
            # Base64 encoded image
            # Rough estimate: (base64_length / 3) + overhead
            return (len(url_str) // 3) + 2000
        # URL-based image
        return 5000

    return 5000  # Default image token estimate


class TokenCounter:
    """Provider-specific token counting."""

    @staticmethod
    def count_tokens_for_model(
        messages: list[BaseMessage],
        model_name: str,
        tools: list | None = None,
        system_prompt: str | None = None,
    ) -> int:
        """
        Count total tokens for a request, accounting for messages, tools, and system prompt.

        Routes to provider-specific token counting.

        Args:
            messages: List of conversation messages
            model_name: Model identifier
            tools: Optional list of tool definitions
            system_prompt: Optional system prompt

        Returns:
            Total token count
        """
        try:
            from app.llm.google_provider import is_google_model
            from app.llm.google_provider import GoogleProvider
            from app.llm.unified_provider import UnifiedProvider

            if is_google_model(model_name):
                return GoogleProvider.count_tokens(
                    messages, model_name, tools, system_prompt
                )
            else:
                return UnifiedProvider.count_tokens(
                    messages, model_name, tools, system_prompt
                )
        except Exception as e:
            logger.error(f"Token counting failed for {model_name}: {e}", exc_info=True)
            # Fallback to conservative estimate
            return TokenCounter._count_tokens_fallback(messages, tools, system_prompt)

    @staticmethod
    def count_tokens_optimized(
        messages: list[BaseMessage],
        model_name: str,
        tools: list | None = None,
        system_prompt: str | None = None,
        use_stored_counts: bool = True,
    ) -> int:
        """
        Optimized token counting that uses stored token counts from database.

        This method checks if messages have pre-calculated token counts (stored in
        metadata) and uses them instead of recalculating. Only tools and system
        prompt are counted fresh each time.

        Args:
            messages: List of conversation messages
            model_name: Model identifier
            tools: Optional list of tool definitions
            system_prompt: Optional system prompt
            use_stored_counts: Whether to use stored token counts (default: True)

        Returns:
            Total token count
        """
        message_tokens = 0

        if use_stored_counts:
            # Try to use stored token counts
            stored_count = 0
            needs_calculation = []

            for msg in messages:
                # Check if message has stored token count in metadata
                token_count = None
                if hasattr(msg, "additional_kwargs"):
                    token_count = msg.additional_kwargs.get("token_count")

                if token_count is not None:
                    stored_count += token_count
                else:
                    needs_calculation.append(msg)

            # Calculate tokens for messages without stored counts
            if needs_calculation:
                fresh_count = TokenCounter.count_tokens_for_model(
                    needs_calculation, model_name, None, None
                )
                message_tokens = stored_count + fresh_count
                logger.debug(
                    f"Token count: {stored_count} from storage, "
                    f"{fresh_count} calculated ({len(needs_calculation)} messages)"
                )
            else:
                message_tokens = stored_count
                logger.debug(f"Token count: {stored_count} all from storage")

        else:
            # Calculate all message tokens from scratch
            message_tokens = TokenCounter.count_tokens_for_model(
                messages, model_name, None, None
            )

        # Always calculate tool and system prompt tokens fresh
        tool_tokens = 0
        if tools:
            try:
                from app.llm.google_provider import is_google_model
                from app.llm.unified_provider import UnifiedProvider

                tools_json = json.dumps(
                    [
                        getattr(t, "dict", dict)()
                        if hasattr(t, "dict")
                        else str(t)
                        for t in tools
                    ]
                )
                # Use provider-specific token counting for tools
                if is_google_model(model_name):
                    tool_tokens = len(tools_json) // 4
                else:
                    # OpenAI uses tiktoken
                    if "gpt" in model_name.lower() or "o1" in model_name.lower() or "o3" in model_name.lower():
                        import tiktoken
                        try:
                            encoding = tiktoken.encoding_for_model(model_name)
                        except KeyError:
                            encoding = tiktoken.get_encoding("cl100k_base")
                        tool_tokens = len(encoding.encode(tools_json))
                    else:
                        # Fallback: character-based
                        tool_tokens = len(tools_json) // 4
            except Exception as e:
                logger.warning(f"Failed to count tool tokens: {e}")
                tool_tokens = len(tools) * 500  # Rough estimate

        prompt_tokens = 0
        if system_prompt:
            try:
                from app.llm.google_provider import is_google_model

                if is_google_model(model_name):
                    prompt_tokens = len(system_prompt) // 4
                else:
                    # OpenAI uses tiktoken
                    if "gpt" in model_name.lower() or "o1" in model_name.lower() or "o3" in model_name.lower():
                        import tiktoken
                        try:
                            encoding = tiktoken.encoding_for_model(model_name)
                        except KeyError:
                            encoding = tiktoken.get_encoding("cl100k_base")
                        prompt_tokens = len(encoding.encode(system_prompt))
                    else:
                        # Fallback: character-based
                        prompt_tokens = len(system_prompt) // 4
            except Exception as e:
                logger.warning(f"Failed to count system prompt tokens: {e}")
                prompt_tokens = len(system_prompt) // 4

        total = message_tokens + tool_tokens + prompt_tokens
        logger.debug(
            f"Total tokens: {total} (messages: {message_tokens}, "
            f"tools: {tool_tokens}, prompt: {prompt_tokens})"
        )

        return total

    @staticmethod
    def _count_openai_tokens(
        messages: list[BaseMessage],
        model_name: str,
        tools: list | None,
        system_prompt: str | None,
    ) -> int:
        """
        Use tiktoken for accurate OpenAI token counting.

        Args:
            messages: List of conversation messages
            model_name: OpenAI model name
            tools: Optional tool definitions
            system_prompt: Optional system prompt

        Returns:
            Total token count
        """
        try:
            import tiktoken

            # Get encoding for model
            try:
                encoding = tiktoken.encoding_for_model(model_name)
            except KeyError:
                # Fallback for newer models not in tiktoken
                encoding = tiktoken.get_encoding("cl100k_base")

            total_tokens = 0

            # Count message tokens
            for message in messages:
                # Per message overhead (role, formatting)
                total_tokens += 4

                # Count content tokens
                if isinstance(message.content, str):
                    total_tokens += len(encoding.encode(message.content))
                elif isinstance(message.content, list):
                    # Handle multimodal content
                    for item in message.content:
                        if isinstance(item, dict):
                            if item.get("type") == "text":
                                text = item.get("text", "")
                                total_tokens += len(encoding.encode(text))
                            elif item.get("type") in ["image_url", "image"]:
                                total_tokens += _estimate_image_tokens(item)
                        elif isinstance(item, str):
                            total_tokens += len(encoding.encode(item))

                # Count tool calls
                if hasattr(message, "tool_calls") and message.tool_calls:
                    for tool_call in message.tool_calls:
                        tool_json = json.dumps(tool_call)
                        total_tokens += len(encoding.encode(tool_json))

                # Count tool responses
                if isinstance(message, ToolMessage):
                    # Tool message content
                    if isinstance(message.content, str):
                        total_tokens += len(encoding.encode(message.content))

            # Add system prompt tokens
            if system_prompt:
                total_tokens += len(encoding.encode(system_prompt))

            # Add tool definition tokens
            if tools:
                # LangChain StructuredTool.dict() includes a `func` callable field
                # which is not JSON-serializable, so strip callables before dumping.
                def _safe_tool_dict(t: object) -> dict | str:
                    if hasattr(t, "dict"):
                        try:
                            return {k: v for k, v in t.dict().items() if not callable(v)}
                        except Exception:
                            return str(t)
                    return str(t)

                tools_json = json.dumps([_safe_tool_dict(t) for t in tools])
                total_tokens += len(encoding.encode(tools_json))

            return total_tokens

        except ImportError:
            logger.warning("tiktoken not available, using fallback for OpenAI")
            return TokenCounter._count_tokens_fallback(messages, tools, system_prompt)
        except Exception as e:
            logger.error(f"OpenAI token counting failed: {e}", exc_info=True)
            return TokenCounter._count_tokens_fallback(messages, tools, system_prompt)

    @staticmethod
    def _count_anthropic_tokens(
        messages: list[BaseMessage],
        model_name: str,
        tools: list | None,
        system_prompt: str | None,
    ) -> int:
        """
        Use Anthropic SDK's count_tokens() for accurate counting.

        Args:
            messages: List of conversation messages
            model_name: Anthropic model name
            tools: Optional tool definitions
            system_prompt: Optional system prompt

        Returns:
            Total token count
        """
        try:
            from anthropic import Anthropic
            from app.core.config import app_config

            # Initialize client with EnterpriseGPT proxy configuration
            # The base_url should be the proxy endpoint without the /messages suffix
            # so the SDK can append /messages/count_tokens
            base_url = f"{app_config.enterprisegpt_private_endpoint or app_config.enterprisegpt_endpoint}/aws/v1"
            client = Anthropic(
                api_key=app_config.enterprisegpt_api_key,
                base_url=base_url
            )

            # Convert LangChain messages to Anthropic format
            anthropic_messages = []
            for msg in messages:
                if isinstance(msg, HumanMessage):
                    anthropic_messages.append({"role": "user", "content": str(msg.content)})
                elif isinstance(msg, AIMessage):
                    # Handle AI messages with potential tool calls
                    content = str(msg.content) if msg.content else ""
                    anthropic_messages.append({"role": "assistant", "content": content})
                elif isinstance(msg, ToolMessage):
                    # Tool results are typically included in user messages in Anthropic format
                    anthropic_messages.append({
                        "role": "user",
                        "content": f"Tool result: {msg.content}"
                    })
                # SystemMessages are handled separately via system parameter

            # Prepare tools in Anthropic format
            anthropic_tools = None
            if tools:
                try:
                    from langchain_core.utils.function_calling import convert_to_openai_tool

                    anthropic_tools = []
                    for t in tools:
                        try:
                            # Convert LangChain tool to OpenAI format, then extract schema
                            openai_tool = convert_to_openai_tool(t)
                            function_def = openai_tool["function"]

                            anthropic_tool = {
                                "name": function_def["name"],
                                "description": function_def.get("description", ""),
                                "input_schema": function_def.get("parameters", {}),
                            }
                            anthropic_tools.append(anthropic_tool)
                        except Exception as tool_error:
                            logger.warning(f"Failed to convert tool {getattr(t, 'name', str(t))} for Anthropic: {tool_error}")

                    if not anthropic_tools:
                        anthropic_tools = None
                except Exception as tool_error:
                    logger.warning(f"Failed to format tools for Anthropic: {tool_error}")
                    anthropic_tools = None

            # Count tokens using Anthropic SDK
            # Note: Some SDK versions may not have count_tokens method
            if hasattr(client.messages, "count_tokens"):
                token_count = client.messages.count_tokens(
                    model=model_name,
                    messages=anthropic_messages,
                    system=system_prompt if system_prompt else "",
                    tools=anthropic_tools if anthropic_tools else [],
                )
                return token_count
            # SDK doesn't have count_tokens, fall back to character estimation
            logger.warning(
                "Anthropic SDK doesn't have count_tokens method, using fallback"
            )
            return TokenCounter._count_tokens_fallback(
                messages, tools, system_prompt
            )

        except ImportError:
            logger.warning("Anthropic SDK not available, using fallback")
            return TokenCounter._count_tokens_fallback(messages, tools, system_prompt)
        except Exception as e:
            logger.warning(f"Anthropic token counting failed: {e}, using fallback")
            return TokenCounter._count_tokens_fallback(messages, tools, system_prompt)

    @staticmethod
    def _count_gemini_tokens(
        messages: list[BaseMessage],
        model_name: str,
        tools: list | None,
        system_prompt: str | None,
    ) -> int:
        """
        Use Google GenAI SDK's count_tokens() for accurate counting.

        Args:
            messages: List of conversation messages
            model_name: Gemini model name
            tools: Optional tool definitions
            system_prompt: Optional system prompt

        Returns:
            Total token count
        """
        try:
            from google import genai
            from langchain_core.utils.function_calling import convert_to_openai_tool
            from app.core.config import app_config

            # Initialize client with API key from config
            client = genai.Client(api_key=app_config.enterprisegpt_api_key)

            # Convert LangChain messages to Gemini format
            gemini_contents = []

            for msg in messages:
                if isinstance(msg, HumanMessage):
                    gemini_contents.append({
                        "role": "user",
                        "parts": [{"text": str(msg.content)}]
                    })
                elif isinstance(msg, AIMessage):
                    content = str(msg.content) if msg.content else ""
                    gemini_contents.append({
                        "role": "model",
                        "parts": [{"text": content}]
                    })
                elif isinstance(msg, ToolMessage):
                    # Tool results as user messages
                    gemini_contents.append({
                        "role": "user",
                        "parts": [{"text": f"Tool result: {msg.content}"}]
                    })

            # Prepare count_tokens request parameters
            count_tokens_kwargs = {
                "model": model_name,
                "contents": gemini_contents
            }

            # Add system instruction if present (use camelCase: systemInstruction)
            if system_prompt:
                count_tokens_kwargs["systemInstruction"] = {
                    "parts": [{"text": system_prompt}]
                }

            # Convert and add tools if present
            if tools:
                gemini_tools = []
                for tool in tools:
                    try:
                        openai_tool = convert_to_openai_tool(tool)
                        function_def = openai_tool["function"]

                        gemini_tool = {
                            "name": function_def["name"],
                            "description": function_def.get("description", ""),
                            "parameters": function_def.get("parameters", {}),
                        }
                        gemini_tools.append(gemini_tool)
                    except Exception as tool_error:
                        logger.warning(f"Failed to convert tool for token counting: {tool_error}")

                if gemini_tools:
                    count_tokens_kwargs["tools"] = [{"function_declarations": gemini_tools}]

            # Count tokens using Gemini API
            response = client.models.count_tokens(**count_tokens_kwargs)
            total_tokens = response.total_tokens

            return total_tokens

        except ImportError:
            logger.warning("Google GenAI SDK not available, using fallback")
            return TokenCounter._count_tokens_fallback(messages, tools, system_prompt)
        except Exception as e:
            logger.warning(f"Gemini token counting failed: {e}, using fallback")
            return TokenCounter._count_tokens_fallback(messages, tools, system_prompt)

    @staticmethod
    def _count_tokens_fallback(
        messages: list[BaseMessage],
        tools: list | None,
        system_prompt: str | None,
    ) -> int:
        """
        Character-based token estimation fallback.

        Uses a conservative estimate of ~1 token per 4 characters.

        Args:
            messages: List of conversation messages
            tools: Optional tool definitions
            system_prompt: Optional system prompt

        Returns:
            Estimated token count
        """
        total_chars = 0

        # Count message characters
        for message in messages:
            if isinstance(message.content, str):
                total_chars += len(message.content)
            elif isinstance(message.content, list):
                for item in message.content:
                    if isinstance(item, dict):
                        if item.get("type") == "text":
                            total_chars += len(item.get("text", ""))
                        elif item.get("type") in ["image_url", "image"]:
                            total_chars += _estimate_image_tokens(item) * 4
                    elif isinstance(item, str):
                        total_chars += len(item)

            # Count tool calls
            if hasattr(message, "tool_calls") and message.tool_calls:
                for tool_call in message.tool_calls:
                    total_chars += len(json.dumps(tool_call))

        # Count system prompt
        if system_prompt:
            total_chars += len(system_prompt)

        # Count tools
        if tools:
            try:
                tools_str = json.dumps([str(t) for t in tools])
                total_chars += len(tools_str)
            except Exception:
                # Rough estimate if serialization fails
                total_chars += len(tools) * 500

        # Convert to tokens: ~1 token per 4 characters
        estimated_tokens = total_chars // 4

        return max(estimated_tokens, 1)
