"""
Unified LLM provider handler for OpenAI, Anthropic, and Azure AI.

These providers use the EnterpriseGPT unified API and share most of the same logic.
This module extracts their common implementation.
"""

import logging
from typing import Any, Union

from langchain_openai import ChatOpenAI

from app.core.config import app_config
from app.llm._token_utils import read_usage_field

logger = logging.getLogger(__name__)

# Constants
TEMP_RESTRICTED_MODELS = ["o3", "o3-mini", "gpt-5"]


class UnifiedProvider:
    """Handler for providers that use the EnterpriseGPT unified API."""

    # Models that require the Responses API endpoint (/v1/responses) instead of
    # Chat Completions (/unified/v1/chat/completions).  These models use OpenAI's
    # Responses API natively; EnterpriseGPT's unified Chat Completions endpoint cannot
    # convert their tool call responses back to Chat Completions format correctly
    # (tool names come back null, arguments empty, IDs corrupted).
    _RESPONSES_API_MODELS = {"gpt-5.4-pro"}

    @staticmethod
    def _needs_responses_api(model_name: str) -> bool:
        """Return True if the model must use the Responses API endpoint."""
        if not model_name:
            return False
        model_lower = model_name.lower()
        return any(m in model_lower for m in UnifiedProvider._RESPONSES_API_MODELS)

    @staticmethod
    def create_unified_llm(
        model: str,
        temperature: float,
        timeout: int | None,
        max_tokens: int | None,
        include_temperature: bool = True,
        use_non_tracking_gpt_key: bool = True
    ) -> ChatOpenAI:
        """Create a ChatOpenAI instance using the unified API."""
        unified_api_key = app_config.enterprisegpt_private_api_key_non_tracking if use_non_tracking_gpt_key else app_config.enterprisegpt_private_api_key

        if UnifiedProvider._needs_responses_api(model):
            base_url = app_config.enterprisegpt_private_endpoint + "/v1/"
            # /v1/responses expects bare model name without provider prefix
            bare_model = model.removeprefix("openai/")
            params = {
                "model": bare_model,
                "api_key": unified_api_key,
                "base_url": base_url,
                "timeout": timeout,
                "max_tokens": max_tokens,
                "use_responses_api": True,
            }
            if include_temperature:
                params["temperature"] = temperature
            logger.info(
                "Creating Responses API LLM with model: %s (endpoint: /v1/responses)",
                model,
            )
            return ChatOpenAI(**params)

        unified_base_url = app_config.enterprisegpt_private_endpoint + "/unified/v1/"
        params = {
            "model": model,
            "api_key": unified_api_key,
            "base_url": unified_base_url,
            "timeout": timeout,
            "max_tokens": max_tokens,
            # Per OpenAI streaming spec, usage is omitted from streamed responses unless
            # the client opts in. LangGraph's astream_events causes this wrapper to stream
            # under the hood, so without this flag Anthropic / non-gpt-5.4-pro OpenAI /
            # Azure AI calls return no usage — breaking context-panel actuals. Setting
            # stream_usage=True makes LangChain send stream_options.include_usage=true and
            # aggregate the final usage chunk into AIMessage.usage_metadata.
            "stream_usage": True,
        }

        if include_temperature:
            params["temperature"] = temperature

        logger.info("Creating Unified API LLM with model: %s with non_tracking_flag: %s", model, use_non_tracking_gpt_key)
        return ChatOpenAI(**params)

    @staticmethod
    def create_openai_llm(
        openai_model: str,
        temperature: float,
        timeout: int | None,
        max_tokens: int | None,
        use_non_tracking_gpt_key: bool = True
    ) -> ChatOpenAI:
        """Create OpenAI LLM instance."""
        is_temp_restricted = any(pattern in openai_model.lower() for pattern in TEMP_RESTRICTED_MODELS)
        if is_temp_restricted:
            logger.info("Detected temperature-restricted model %s, omitting temperature parameter", openai_model)
            return UnifiedProvider.create_unified_llm(
                openai_model, temperature, timeout, max_tokens,
                include_temperature=False, use_non_tracking_gpt_key=use_non_tracking_gpt_key
            )

        return UnifiedProvider.create_unified_llm(
            openai_model, temperature, timeout, max_tokens,
            use_non_tracking_gpt_key=use_non_tracking_gpt_key
        )

    @staticmethod
    def create_anthropic_llm(
        anthropic_model: str,
        temperature: float,
        timeout: int | None,
        max_tokens: int | None,
        enable_extended_thinking: bool,
        thinking_budget_tokens: int | None,
        use_non_tracking_gpt_key: bool = True
    ) -> ChatOpenAI:
        """Create Anthropic LLM instance."""
        # Format model name for unified API
        if not anthropic_model.startswith(("anthropic/", "aws/")):
            anthropic_model = f"aws/{anthropic_model}"

        if enable_extended_thinking and "anthropic" in anthropic_model.lower():
            logger.debug("MAINTENANCE: Extended thinking was requested but should be disabled")
            try:
                from app.streaming import EnterpriseGPTChatAnthropic
                extended_llm = EnterpriseGPTChatAnthropic(
                    model=anthropic_model.removeprefix("aws/"),
                    thinking_budget=thinking_budget_tokens,
                    max_tokens=max_tokens,
                    timeout=timeout,
                    use_non_tracking_gpt_key=use_non_tracking_gpt_key
                )

                logger.debug("Created EnterpriseGPT ChatAnthropic wrapper")

                return extended_llm
            except Exception as extended_thinking_error:
                logger.warning("Failed to create extended thinking: %s", extended_thinking_error)
                logger.debug("Falling back to regular ChatOpenAI")

        return UnifiedProvider.create_unified_llm(
            anthropic_model, temperature, timeout, max_tokens,
            use_non_tracking_gpt_key=use_non_tracking_gpt_key
        )

    @staticmethod
    def create_azure_ai_llm(
        azure_ai_model: str,
        temperature: float,
        timeout: int | None,
        max_tokens: int | None,
        use_non_tracking_gpt_key: bool = True
    ) -> ChatOpenAI:
        """Create Azure AI LLM instance."""
        return UnifiedProvider.create_unified_llm(
            azure_ai_model, temperature, timeout, max_tokens,
            use_non_tracking_gpt_key=use_non_tracking_gpt_key
        )

    @staticmethod
    def transform_image_messages(content: Union[str, list[dict]]) -> Union[str, list[dict]]:
        """
        Transform image messages to be compatible with OpenAI's strict format validation.

        OpenAI only accepts:
        {
            "type": "image_url",
            "image_url": {"url": "data:image/..."}
        }

        But our system includes extra fields like "name" and "size" which other providers
        (like Claude) accept gracefully, but OpenAI rejects with:
        "Invalid chat format. Unexpected keys in a message content image dict."

        Args:
            content: Either a string or list of content parts from parse_user_input()

        Returns:
            Cleaned content with OpenAI-compatible image message format
        """
        if isinstance(content, str):
            # Text-only content, no transformation needed
            return content

        if not isinstance(content, list):
            # Unknown format, return as-is
            return content

        cleaned_parts = []
        images_cleaned = 0

        for part in content:
            if not isinstance(part, dict):
                # Non-dict part, keep as-is
                cleaned_parts.append(part)
                continue

            if part.get("type") == "image_url":
                # This is an image message that needs cleaning for OpenAI
                if "image_url" in part and isinstance(part["image_url"], dict):
                    # Create clean OpenAI-compatible format
                    clean_image_part = {
                        "type": "image_url",
                        "image_url": {
                            "url": part["image_url"]["url"]
                        }
                    }
                    cleaned_parts.append(clean_image_part)
                    images_cleaned += 1

                    logger.debug("Cleaned image message for OpenAI compatibility")
                else:
                    # Malformed image message, keep as-is
                    cleaned_parts.append(part)
                    logger.warning("Found image_url type but missing proper image_url field")
            else:
                # Non-image part, keep as-is
                cleaned_parts.append(part)

        return cleaned_parts

    @staticmethod
    def should_transform_images(model_name: str) -> bool:
        """
        Determine if OpenAI image format transformation should be applied based on model name.

        Args:
            model_name: The model name/identifier

        Returns:
            True if OpenAI transformation should be applied
        """
        if not model_name:
            return False

        # Convert to lowercase for case-insensitive matching
        model_lower = model_name.lower()

        # OpenAI models that need strict image format validation
        openai_patterns = [
            "gpt-",        # gpt-4o, gpt-4, gpt-3.5-turbo, etc.
            "o1-",         # o1-preview, o1-mini
            "o3-",         # o3-mini, o3, etc.
            "openai/",     # openai/gpt-4o from unified API
            "azure/gpt-",  # Azure OpenAI models
        ]

        for pattern in openai_patterns:
            if pattern in model_lower:
                return True

        return False

    @staticmethod
    def extract_token_usage(response: Any) -> dict | None:
        """
        Extract and normalize token usage from unified provider response.

        Handles:
        - Modern LangChain: response.usage_metadata
        - OpenAI format: response.response_metadata['token_usage']
        - Anthropic format: response.response_metadata['usage']

        Args:
            response: LLM API response object

        Returns:
            Dictionary with 'input_tokens', 'output_tokens', 'total_tokens' or None
        """
        try:
            # Try modern LangChain usage_metadata (preferred). See read_usage_field for
            # why direct attribute access doesn't work in recent LangChain versions.
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                usage = response.usage_metadata
                return {
                    "input_tokens": read_usage_field(usage, "input_tokens"),
                    "output_tokens": read_usage_field(usage, "output_tokens"),
                    "total_tokens": read_usage_field(usage, "total_tokens"),
                }

            # Try response_metadata (older LangChain versions)
            if hasattr(response, "response_metadata") and response.response_metadata:
                metadata = response.response_metadata

                # OpenAI format
                if "token_usage" in metadata:
                    usage = metadata["token_usage"]
                    return {
                        "input_tokens": usage.get("prompt_tokens", 0),
                        "output_tokens": usage.get("completion_tokens", 0),
                        "total_tokens": usage.get("total_tokens", 0)
                    }

                # Anthropic format
                if "usage" in metadata:
                    usage = metadata["usage"]
                    return {
                        "input_tokens": usage.get("input_tokens", 0),
                        "output_tokens": usage.get("output_tokens", 0),
                        "total_tokens": usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
                    }

            return None

        except Exception as e:
            logger.debug("Failed to extract token usage from unified provider response: %s", e)
            return None

    @staticmethod
    def prepare_tools_for_model(tools: list[Any]) -> list[Any]:
        """
        Prepare tools for unified provider models (OpenAI, Anthropic, Azure).

        No tool transformation needed for these providers.

        Args:
            tools: List of tools to prepare

        Returns:
            List of tools unchanged
        """
        return tools

    @staticmethod
    def count_tokens(
        messages: list[Any],
        model_name: str,
        tools: list[Any] | None = None,
        system_prompt: str | None = None,
    ) -> int:
        """
        Count tokens for unified provider models (OpenAI, Anthropic, Azure).

        Dispatches to provider-specific token counting based on model name.

        Args:
            messages: List of LangChain messages
            model_name: Model identifier
            tools: Optional list of tools
            system_prompt: Optional system prompt

        Returns:
            Total token count
        """
        from app.utils.token_counter import _detect_provider

        provider = _detect_provider(model_name)

        if provider == "openai":
            from app.utils.token_counter import TokenCounter
            return TokenCounter._count_openai_tokens(
                messages, model_name, tools, system_prompt
            )
        if provider == "anthropic":
            from app.utils.token_counter import TokenCounter
            return TokenCounter._count_anthropic_tokens(
                messages, model_name, tools, system_prompt
            )
        if provider == "azure_ai":
            from app.utils.token_counter import TokenCounter
            return TokenCounter._count_tokens_fallback(
                messages, tools, system_prompt
            )
        from app.utils.token_counter import TokenCounter
        return TokenCounter._count_tokens_fallback(
            messages, tools, system_prompt
        )
