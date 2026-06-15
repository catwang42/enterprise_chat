"""
Model Router - Central dispatcher for LLM provider management.

This module routes LLM requests to the appropriate provider
(Google, OpenAI, Anthropic, or Azure) and manages provider-specific behaviors.
"""

import logging
from typing import Any

from app.agents.config import LLMProvider
from app.llm.google_provider import GoogleProvider, is_google_model
from app.llm.unified_provider import UnifiedProvider

logger = logging.getLogger(__name__)


class ModelRouter:
    """Routes LLM requests to appropriate provider handlers."""

    @staticmethod
    def detect_provider_from_model_name(model_name: str) -> LLMProvider:
        """
        Detect LLM provider from model name pattern.

        Args:
            model_name: The model name/ID to analyze

        Returns:
            LLMProvider enum value

        Examples:
            >>> detect_provider_from_model_name("gpt-4o")
            LLMProvider.OPENAI
            >>> detect_provider_from_model_name("claude-3-5-sonnet")
            LLMProvider.ANTHROPIC
            >>> detect_provider_from_model_name("gemini-2.0-flash")
            LLMProvider.GOOGLE
        """
        model_lower = model_name.lower()

        if "gpt" in model_lower or "o1" in model_lower or "o3" in model_lower:
            return LLMProvider.OPENAI
        elif "claude" in model_lower or "anthropic" in model_lower or "aws/" in model_lower:
            return LLMProvider.ANTHROPIC
        elif "gemini" in model_lower:
            return LLMProvider.GOOGLE
        elif "azure" in model_lower:
            return LLMProvider.AZURE_AI
        else:
            logger.warning(f"Unknown model pattern: {model_name}, defaulting to OpenAI")
            return LLMProvider.OPENAI

    @staticmethod
    def create_provider_model_config(
        provider: LLMProvider,
        model_name: str
    ) -> tuple[str | None, str | None, str | None, str | None]:
        """
        Create provider-specific model configuration tuple.

        Given a provider and model name, returns a tuple where only the
        provider's field is populated with the model name.

        Args:
            provider: The LLM provider
            model_name: The model name to use

        Returns:
            Tuple of (openai_model, anthropic_model, google_model, azure_ai_model)

        Examples:
            >>> create_provider_model_config(LLMProvider.OPENAI, "gpt-4o")
            ("gpt-4o", None, None, None)
            >>> create_provider_model_config(LLMProvider.ANTHROPIC, "claude-3-5-sonnet")
            (None, "claude-3-5-sonnet", None, None)
        """
        models = {
            LLMProvider.OPENAI: (model_name, None, None, None),
            LLMProvider.ANTHROPIC: (None, model_name, None, None),
            LLMProvider.GOOGLE: (None, None, model_name, None),
            LLMProvider.AZURE_AI: (None, None, None, model_name)
        }
        return models[provider]

    @staticmethod
    def get_model_name_from_config(config: Any, provider: LLMProvider) -> str | None:
        """
        Extract the appropriate model name from config based on provider.

        Args:
            config: Agent config object with model fields (openai_model, anthropic_model, etc.)
            provider: The LLM provider enum

        Returns:
            Model name string or None
        """
        model_mapping = {
            LLMProvider.OPENAI: getattr(config, "openai_model", None),
            LLMProvider.ANTHROPIC: getattr(config, "anthropic_model", None),
            LLMProvider.GOOGLE: getattr(config, "google_model", None),
            LLMProvider.AZURE_AI: getattr(config, "azure_ai_model", None),
        }
        return model_mapping.get(provider)

    @staticmethod
    def check_locked_temperature(agent_name: str | None, temperature: float) -> float:
        """Check for locked temperature configuration and return appropriate temperature."""
        if not agent_name:
            return temperature

        try:
            from app.agents.config.permissions import get_locked_temperature_for_agent
            locked_temp_config = get_locked_temperature_for_agent(agent_name)
            if locked_temp_config:
                locked_temp = locked_temp_config["temperature"]
                logger.info("Using locked temperature %s for agent '%s' (locked by: %s)",
                           locked_temp, agent_name, locked_temp_config["locked_by"])
                return locked_temp
        except Exception as e:
            logger.warning("Could not check locked temperature for agent '%s': %s", agent_name, e)

        return temperature

    @staticmethod
    def create_llm(
        provider: LLMProvider,
        openai_model: str = "gpt-4o",
        anthropic_model: str | None = None,
        google_model: str | None = None,
        azure_ai_model: str | None = None,
        temperature: float = 0.7,
        timeout: int | None = 600,
        max_tokens: int | None = 50000,
        enable_extended_thinking: bool = False,
        thinking_budget_tokens: int | None = None,
        agent_name: str | None = None,
        use_non_tracking_gpt_key: bool = True
    ) -> Any:
        """
        Create an LLM instance for the specified provider.

        Args:
            provider: The LLM provider to use
            openai_model: OpenAI model name (used when provider is OPENAI)
            anthropic_model: Anthropic model name (used when provider is ANTHROPIC)
            google_model: Google model name (used when provider is GOOGLE)
            azure_ai_model: Azure AI model name (used when provider is AZURE_AI)
            temperature: Temperature setting
            timeout: Request timeout in seconds
            max_tokens: Maximum tokens for response
            enable_extended_thinking: Whether to enable extended thinking (Anthropic)
            thinking_budget_tokens: Budget for extended thinking
            agent_name: Agent name for locked temperature checks
            use_non_tracking_gpt_key: Whether to use non tracking gpt key (for Evalshub)

        Returns:
            LLM instance for the specified provider
        """
        # TEMPORARILY DISABLE EXTENDED THINKING FOR MAINTENANCE
        if enable_extended_thinking:
            logger.debug("Extended thinking was requested but is temporarily disabled for maintenance")
        enable_extended_thinking = False

        # Check for locked temperature configuration
        temperature = ModelRouter.check_locked_temperature(agent_name, temperature)

        # Route to appropriate provider
        if provider == LLMProvider.GOOGLE:
            return GoogleProvider.create_llm(
                google_model, temperature, timeout, max_tokens,
                use_non_tracking_gpt_key=use_non_tracking_gpt_key
            )

        if provider == LLMProvider.OPENAI:
            return UnifiedProvider.create_openai_llm(
                openai_model, temperature, timeout, max_tokens,
                use_non_tracking_gpt_key=use_non_tracking_gpt_key
            )

        if provider == LLMProvider.ANTHROPIC:
            return UnifiedProvider.create_anthropic_llm(
                anthropic_model, temperature, timeout, max_tokens,
                enable_extended_thinking, thinking_budget_tokens,
                use_non_tracking_gpt_key=use_non_tracking_gpt_key
            )

        if provider == LLMProvider.AZURE_AI:
            return UnifiedProvider.create_azure_ai_llm(
                azure_ai_model, temperature, timeout, max_tokens,
                use_non_tracking_gpt_key=use_non_tracking_gpt_key
            )

        raise ValueError(f"Unsupported LLM provider: {provider}")

    @staticmethod
    def prepare_messages(messages: list[Any], model_name: str) -> list[Any]:
        """
        Apply provider-specific message transformations.

        Args:
            messages: List of LangChain messages
            model_name: The model name to determine which transformations to apply

        Returns:
            List of transformed messages
        """
        if not messages or not model_name:
            return messages

        # Google provider handles image compression and context management
        if is_google_model(model_name):
            return GoogleProvider.prepare_messages(messages)

        # OpenAI models require strict image format — strip extra fields like
        # "name" and "size" that other providers (Claude) accept gracefully.
        # Also add a vision hint so the model analyzes inline images directly
        # instead of calling read_uploaded_file (which returns raw binary and
        # blows up the context window).
        if UnifiedProvider.should_transform_images(model_name):
            from langchain_core.messages import HumanMessage
            transformed = []
            for msg in messages:
                if isinstance(msg, HumanMessage) and isinstance(msg.content, list):
                    cleaned_content = UnifiedProvider.transform_image_messages(msg.content)
                    has_inline_image = any(
                        isinstance(part, dict) and part.get("type") == "image_url"
                        for part in cleaned_content
                    )
                    if has_inline_image:
                        cleaned_content = cleaned_content + [{
                            "type": "text",
                            "text": (
                                "[System: The image is included directly in this message. "
                                "Analyze it using your vision capability. "
                                "Do NOT call read_uploaded_file for images already visible here.]"
                            ),
                        }]
                    transformed.append(HumanMessage(content=cleaned_content))
                else:
                    transformed.append(msg)
            return transformed

        return messages

    @staticmethod
    def prepare_tools(tools: list[Any], model_name: str) -> list[Any]:
        """
        Prepare tools for the specific model, applying provider-specific transformations.

        Routes to provider-specific tool preparation based on model name.

        Args:
            tools: List of tools to prepare
            model_name: Model name to determine provider

        Returns:
            List of prepared tools
        """
        if not tools:
            return tools

        if is_google_model(model_name):
            return GoogleProvider.prepare_tools_for_model(tools)

        return UnifiedProvider.prepare_tools_for_model(tools)

    @staticmethod
    def normalize_response(response: Any, model_name: str | None = None) -> dict | None:
        """
        Normalize and extract token usage from LLM response.

        Routes to provider-specific token extraction based on model name.

        Args:
            response: LLM API response object
            model_name: Optional model name to determine provider

        Returns:
            Dictionary with normalized token usage or None
        """
        if model_name and is_google_model(model_name):
            return GoogleProvider.extract_token_usage(response)

        return UnifiedProvider.extract_token_usage(response)
