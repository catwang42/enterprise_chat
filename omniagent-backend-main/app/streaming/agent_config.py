"""
Agent configuration utilities for both extended thinking and non-extended thinking flows.

This module consolidates all agent setup, configuration, and database connection
utilities used across different streaming flows.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, ClassVar

from langchain_core.messages import SystemMessage
from pydantic import BaseModel, Field

from app.agents.config import EnterpriseGPTAnthropicModel, LLMProvider
from app.agents.config.permissions import (
    get_locked_extended_thinking_for_agent,
    get_locked_model_for_agent,
    get_locked_temperature_for_agent,
)
from app.utils.constants import (
    DEFAULT_AZURE_AI_MODEL,
    DEFAULT_GOOGLE_MODEL,
    DEFAULT_OPENAI_MODEL,
    DEFAULT_TEMPERATURE,
)

from .constants import (
    AGENT_DEFAULT_RECURSION_LIMIT,
    DEFAULT_MAX_TOKENS,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_THINKING_BUDGET_TOKENS,
)

# Global agent cache
_agent_cache = {}
_agent_cache_lock = asyncio.Lock()

logger = logging.getLogger(__name__)


# ===================================
# Configuration Data Models
# ===================================


class MCPRankingItem(BaseModel):
    """Model for MCP server ranking configuration."""
    id: str = Field(..., description="MCP server ID")
    rank: int = Field(..., description="Ranking position (lower is higher priority)")


class AgentConfig(BaseModel):
    """Configuration for agent setup and execution."""
    agent_type: str = "insights_generation"
    agent_name: str | None = None
    use_non_tracking_gpt_key: bool = False
    llm_provider: LLMProvider = LLMProvider.ANTHROPIC
    openai_model: str | None = None
    anthropic_model: str | None = None
    google_model: str | None = None
    azure_ai_model: str | None = None
    temperature: float = 0.0
    timeout: int = DEFAULT_REQUEST_TIMEOUT
    max_tokens: int = DEFAULT_MAX_TOKENS
    enable_extended_thinking: bool = False
    thinking_budget_tokens: int = DEFAULT_THINKING_BUDGET_TOKENS
    enabled_mcps: list[str] | None = None
    mcp_ranking: list[dict] | None = None
    tool_selections: dict[str, list[str] | None] | None = None
    selected_skills: list[str] | None = None
    username: str | None = None
    groups: list[str] | None = None
    auth_session_id: str | None = None
    is_sub_agent: bool = False
    system_prompt_override: str | None = None

    def get_agent_name(self) -> str:
        """Get the agent name string, preferring agent_name over agent_type."""
        return self.agent_name or self.agent_type


class SessionConfig(BaseModel):
    """Configuration for session management."""
    session_id: str
    user_id: str
    app_name: str
    user_input: str


@dataclass
class LLMConfig:
    """Configuration class for LLM parameters."""
    provider: LLMProvider = LLMProvider.OPENAI
    openai_model: str = DEFAULT_OPENAI_MODEL
    anthropic_model: str | None = None
    google_model: str = DEFAULT_GOOGLE_MODEL
    azure_ai_model: str = DEFAULT_AZURE_AI_MODEL
    temperature: float = DEFAULT_TEMPERATURE
    timeout: int | None = 600
    max_tokens: int | None = 8000
    enable_extended_thinking: bool = False
    thinking_budget_tokens: int | None = None
    agent_name: str | None = None

    def __post_init__(self) -> None:
        if self.anthropic_model is None:
            self.anthropic_model = EnterpriseGPTAnthropicModel.CLAUDE_35_SONNET.value


@dataclass
class MCPConnectionConfig:
    """Configuration for MCP connections."""
    enabled_mcps: list[str] | None = None
    mcp_ranking: list[dict] | None = None
    tool_selections: dict[str, list[str] | None] | None = None


@dataclass
class AgentFactoryConfig:
    """Configuration for agent factory creation."""
    username: str | None = None
    agent_type: str = "insights_generation"
    agent_name: str | None = None
    session_id: str | None = None
    mcp_config: MCPConnectionConfig = None

    def __post_init__(self) -> None:
        if self.mcp_config is None:
            self.mcp_config = MCPConnectionConfig()

    def get_agent_name(self) -> str:
        """Get the agent name string, preferring agent_name over agent_type."""
        return self.agent_name or self.agent_type


class AgentConfigurationManager:
    """Manages agent configuration operations including defaults and locked configs."""

    # Provider mappings as class constants
    PROVIDER_MAPPING: ClassVar[dict[str, LLMProvider]] = {
        "openai": LLMProvider.OPENAI,
        "anthropic": LLMProvider.ANTHROPIC,
        "google": LLMProvider.GOOGLE,
        "azure_ai": LLMProvider.AZURE_AI
    }

    MODEL_ATTR_MAPPING: ClassVar[dict[LLMProvider, str]] = {
        LLMProvider.OPENAI: "openai_model",
        LLMProvider.ANTHROPIC: "anthropic_model",
        LLMProvider.GOOGLE: "google_model",
        LLMProvider.AZURE_AI: "azure_ai_model"
    }

    @classmethod
    def apply_model_defaults(cls, config: Any) -> Any:
        """Apply default model values when None."""
        config.openai_model = config.openai_model or DEFAULT_OPENAI_MODEL
        config.anthropic_model = config.anthropic_model or EnterpriseGPTAnthropicModel.CLAUDE_4_SONNET.value
        config.google_model = config.google_model or DEFAULT_GOOGLE_MODEL
        config.azure_ai_model = config.azure_ai_model or DEFAULT_AZURE_AI_MODEL
        return config

    @classmethod
    def apply_locked_model_config(cls, config: Any) -> Any:
        """Apply locked model configuration if available."""
        try:
            # Pass username to support user-specific locks (e.g. for Insights Lab)
            locked_config = get_locked_model_for_agent(
                config.get_agent_name(),
                getattr(config, "username", None)
            )

            if locked_config:
                logger.info("Using locked model: %s for %s",
                           locked_config["model_name"], config.get_agent_name())

                config.llm_provider = cls.PROVIDER_MAPPING.get(
                    locked_config["model_provider"], config.llm_provider
                )
                model_id = locked_config["model_id"]

                # Set the appropriate model based on provider
                if config.llm_provider in cls.MODEL_ATTR_MAPPING:
                    attr_name = cls.MODEL_ATTR_MAPPING[config.llm_provider]
                    setattr(config, attr_name, model_id)

        except Exception:
            logger.exception("Error checking locked model config")

        return config

    @classmethod
    def apply_locked_thinking_config(cls, config: Any) -> Any:
        """Apply locked extended thinking configuration if available."""
        try:
            # Pass username to support user-specific locks (e.g. for Insights Lab)
            locked_config = get_locked_extended_thinking_for_agent(
                config.get_agent_name(),
                getattr(config, "username", None)
            )

            if locked_config:
                logger.info("Using locked extended thinking config for %s", config.get_agent_name())
                config.enable_extended_thinking = locked_config["enable_extended_thinking"]
                config.thinking_budget_tokens = locked_config["thinking_budget_tokens"]
        except Exception:
            logger.exception("Error checking locked thinking config")

        return config

    @classmethod
    def apply_locked_temperature_config(cls, config: Any) -> Any:
        """Apply locked temperature configuration if available."""
        try:
            # Pass username to support user-specific locks (e.g. for Insights Lab)
            locked_config = get_locked_temperature_for_agent(
                config.get_agent_name(),
                getattr(config, "username", None)
            )

            if locked_config:
                logger.info("Using locked temperature: %s for %s",
                           locked_config["temperature"], config.get_agent_name())
                config.temperature = locked_config["temperature"]
        except Exception:
            logger.exception("Error checking locked temperature config")

        return config

    @classmethod
    def configure_agent(cls, config: Any) -> Any:
        """Apply all configuration steps in the correct order."""
        return cls.apply_locked_temperature_config(
            cls.apply_locked_thinking_config(
                cls.apply_locked_model_config(
                    cls.apply_model_defaults(config)
                )
            )
        )


class AgentCacheManager:
    """Manages agent cache operations."""

    @staticmethod
    def clear_cache() -> None:
        """Clear the agent cache to ensure fresh agents are created."""
        _agent_cache.clear()
        logger.info("Agent cache cleared")

    @staticmethod
    def get_cache_key(agent_type: str, thread_id: str) -> tuple:
        """Generate cache key for agent."""
        return (agent_type, thread_id)

    @staticmethod
    def get_cached_agent(cache_key: tuple) -> tuple | None:
        """Get cached agent factory and MCP client."""
        return _agent_cache.get(cache_key)

    @staticmethod
    def cache_agent(cache_key: tuple, agent_factory: Any, mcp_client: Any) -> None:
        """Cache agent factory and MCP client."""
        _agent_cache[cache_key] = (agent_factory, mcp_client)
        logger.info("Agent factory cached for %s", cache_key)

    @staticmethod
    def invalidate_agent(cache_key: tuple) -> None:
        """Remove a specific cache entry, forcing recreation on next use."""
        if cache_key in _agent_cache:
            del _agent_cache[cache_key]
            logger.info("Agent cache invalidated for %s", cache_key)


def clear_agent_cache() -> None:
    """Backward compatibility function for clearing agent cache."""
    AgentCacheManager.clear_cache()


# Clear cache on module load
AgentCacheManager.clear_cache()


async def get_checkpointer_context():
    """
    Get a resilient PostgreSQL checkpointer with automatic retry logic.

    Centralizes the database connection logic used across different flows.
    The returned checkpointer handles transient connection failures automatically.

    Returns:
        ResilientPostgresSaver: Checkpointer with retry logic wrapping CustomAsyncPostgresSaver
    """
    try:
        from app.storage.connection import DATABASE_URL
        from app.storage.langgraph_connection import (
            CustomAsyncPostgresSaver,
            ResilientPostgresSaver,
        )

        # Convert DATABASE_URL from psycopg format to standard postgresql format
        postgres_url = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")

        # Create the base checkpointer context manager
        base_checkpointer_cm = CustomAsyncPostgresSaver.from_conn_string(postgres_url)

        # Wrap with resilient layer for automatic retry on transient failures
        checkpointer = ResilientPostgresSaver(
            checkpointer_cm=base_checkpointer_cm,
            conn_string=postgres_url,
            max_retries=3,
            retry_delay=0.5,
        )

        logger.debug("🗄️ Resilient database checkpointer created successfully")
        return checkpointer

    except Exception as db_error:
        logger.error("🗄️ Failed to create database checkpointer: %s", db_error)
        raise


def setup_agent_config(
    thread_id: str,
    recursion_limit: int = AGENT_DEFAULT_RECURSION_LIMIT,
    user_id: str | None = None,
    agent_type: str | None = None,
) -> dict:
    """
    Setup standardized agent configuration.

    Args:
        thread_id: Thread identifier for the conversation
        recursion_limit: Maximum number of recursive calls
        user_id: Optional user ID for metadata (observability/tracing)
        agent_type: Optional agent name string for metadata (observability/tracing)

    Returns:
        Configuration dictionary for agent execution (RunnableConfig-compatible)
    """
    # Check if this session has been forked to a new thread (after summarization)
    from app.services.summarization.service import get_forked_thread_id

    forked_thread_id = get_forked_thread_id(thread_id)
    if forked_thread_id:
        actual_thread_id = forked_thread_id
        logger.info(f"Using forked thread: {forked_thread_id}")
    else:
        actual_thread_id = thread_id
        logger.debug(f"Using original thread: {thread_id}")

    config: dict[str, Any] = {
        "configurable": {"thread_id": actual_thread_id},
        "recursion_limit": recursion_limit,
    }

    # Add metadata for observability (user_id, agent_type) - RunnableConfig compatible
    metadata: dict[str, Any] = {}
    if user_id is not None:
        metadata["user_id"] = user_id
    if agent_type is not None:
        if isinstance(agent_type, str):
            metadata["agent_type"] = agent_type
        elif hasattr(agent_type, "get_agent_name"):
            metadata["agent_type"] = agent_type.get_agent_name()
        else:
            # Fallback for unexpected types
            metadata["agent_type"] = str(agent_type)
    if metadata:
        config["metadata"] = metadata

    logger.debug("🔧 Agent config created for thread: %s", actual_thread_id)
    return config


def configure_agent_with_limits(agent: Any, recursion_limit: int = AGENT_DEFAULT_RECURSION_LIMIT) -> Any:
    """
    Configure agent with recursion limits to prevent infinite loops.

    Args:
        agent: LangGraph agent to configure
        recursion_limit: Maximum number of recursive calls allowed

    Returns:
        Configured agent with limits applied
    """
    configured_agent = agent.with_config({"recursion_limit": recursion_limit})
    logger.debug("🔧 Agent configured with recursion limit: %s", recursion_limit)
    return configured_agent


def enhance_system_instructions(instruction: str) -> str:
    """
    Enhance system instructions with consistent behavior guidelines.

    Args:
        instruction: Base instruction string

    Returns:
        Enhanced instruction with additional guidelines
    """
    if not instruction:
        return ""

    enhancement = "\n\nIMPORTANT: When responding, address only the user's most recent message. Do not repeat or summarize previous parts of the conversation unless specifically asked."
    enhanced_instruction = instruction + enhancement

    logger.debug("🔧 System instruction enhanced: %s chars", len(enhanced_instruction))
    return enhanced_instruction


def bind_system_message_to_llm(llm: Any, instruction: str | None) -> Any:
    """
    Bind enhanced system message to LLM for consistent behavior.

    Args:
        llm: Language model instance
        instruction: System instruction to bind

    Returns:
        LLM with system message bound
    """
    if not instruction:
        logger.warning("No instruction provided to bind")
        return llm

    if not instruction.strip():
        logger.warning("Instruction is empty after stripping whitespace")
        return llm

    enhanced_instruction = enhance_system_instructions(instruction)
    system_message = SystemMessage(content=enhanced_instruction)

    try:
        # Use bind for compatibility with different LLM types
        enhanced_llm = llm.bind(system_message=system_message)
        logger.debug("🔧 System message successfully bound to LLM")
        return enhanced_llm
    except Exception as e:
        logger.warning("🔧 Failed to bind system message to LLM: %s", e)
        # Return original LLM if binding fails
        return llm


def get_recursion_limit_config(recursion_limit: int = AGENT_DEFAULT_RECURSION_LIMIT) -> dict:
    """
    Get recursion limit configuration dictionary.

    Args:
        recursion_limit: Maximum number of recursive calls

    Returns:
        Configuration dictionary for LangGraph
    """
    return {"recursion_limit": recursion_limit}
