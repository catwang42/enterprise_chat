"""
Context window limits for different LLM models.

This module defines the context limits (input + output tokens) for all supported models
and provides utilities to retrieve and work with these limits.
"""

from typing import Dict, Any

# Model context window configurations
# Format: {model_name: {input_limit, output_limit, total_limit, threshold_percentage}}
CONTEXT_LIMITS: Dict[str, Dict[str, Any]] = {
    # Anthropic Claude models
    "anthropic.claude-3-opus-20240229-v1:0": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "anthropic.claude-3-haiku-20240307-v1:0": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "anthropic.claude-3-sonnet-20240229-v1:0": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "anthropic.claude-3-5-sonnet-20240620-v1:0": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "us.anthropic.claude-3-7-sonnet-20250219-v1:0": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "us.anthropic.claude-sonnet-4-20250514-v1:0": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "us.anthropic.claude-sonnet-4-5-20250929-v1:0": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    # 1M context window (GA Mar 2026 per Anthropic; Bedrock) — see https://www.claude.com/blog/1m-context-ga
    "global.anthropic.claude-sonnet-4-6": {
        "input_limit": 936000,
        "output_limit": 64000,
        "total_limit": 1000000,
        "threshold_percentage": 0.8,
    },
    # Anthropic API model names (non-AWS)
    "claude-3-5-sonnet-20241022": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "claude-3-5-haiku-20241022": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "claude-opus-4": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    # OpenAI models
    "gpt-4o": {
        "input_limit": 120000,
        "output_limit": 8000,
        "total_limit": 128000,
        "threshold_percentage": 0.8,
    },
    "gpt-4o-mini": {
        "input_limit": 120000,
        "output_limit": 8000,
        "total_limit": 128000,
        "threshold_percentage": 0.8,
    },
    "o1": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "o1-mini": {
        "input_limit": 120000,
        "output_limit": 8000,
        "total_limit": 128000,
        "threshold_percentage": 0.8,
    },
    "o3": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "o3-mini": {
        "input_limit": 120000,
        "output_limit": 8000,
        "total_limit": 128000,
        "threshold_percentage": 0.8,
    },
    "o3": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "gpt-5.4": {
        "input_limit": 900000,
        "output_limit": 128000,
        "total_limit": 1050000,
        "threshold_percentage": 0.8,
    },
    "gpt-5.4-pro": {
        "input_limit": 900000,
        "output_limit": 128000,
        "total_limit": 1050000,
        "threshold_percentage": 0.8,
    },
    "gpt-5-mini": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    "gpt-5-medium": {
        "input_limit": 180000,
        "output_limit": 20000,
        "total_limit": 200000,
        "threshold_percentage": 0.8,
    },
    # Google models
    "google/gemini-1.5-flash": {
        "input_limit": 900000,
        "output_limit": 100000,
        "total_limit": 1000000,
        "threshold_percentage": 0.8,
    },
    "google/gemini-1.5-pro": {
        "input_limit": 900000,
        "output_limit": 100000,
        "total_limit": 1000000,
        "threshold_percentage": 0.8,
    },
    # Gemini 3.x models (1M token context window)
    "google/gemini-3.1-pro-preview": {
        "input_limit": 900000,
        "output_limit": 100000,
        "total_limit": 1000000,
        "threshold_percentage": 0.8,
    },
    "google/gemini-3.1-flash-lite-preview": {
        "input_limit": 900000,
        "output_limit": 100000,
        "total_limit": 1000000,
        "threshold_percentage": 0.8,
    },
    "google/gemini-3-flash-preview": {
        "input_limit": 900000,
        "output_limit": 100000,
        "total_limit": 1000000,
        "threshold_percentage": 0.8,
    },
    # Google API model names (without prefix)
    "gemini-2.0-flash-exp": {
        "input_limit": 900000,
        "output_limit": 100000,
        "total_limit": 1000000,
        "threshold_percentage": 0.8,
    },
    "gemini-2.0-flash-thinking-exp-01-21": {
        "input_limit": 900000,
        "output_limit": 100000,
        "total_limit": 1000000,
        "threshold_percentage": 0.8,
    },
    # Azure models
    "azure_ai/deepseek-r1": {
        "input_limit": 60000,
        "output_limit": 4000,
        "total_limit": 64000,
        "threshold_percentage": 0.8,
    },
}

# Fallback defaults for unknown models
DEFAULT_CONTEXT_LIMIT = {
    "input_limit": 100000,
    "output_limit": 8000,
    "total_limit": 108000,
    "threshold_percentage": 0.8,
}


def _normalize_model_name(model_name: str) -> str:
    """
    Normalize model name by handling various provider prefixes and formats.

    Args:
        model_name: The model name, potentially with prefixes

    Returns:
        Normalized model name
    """
    if not model_name:
        return model_name

    # Already normalized if it matches our known models
    if model_name in CONTEXT_LIMITS:
        return model_name

    # Try removing common prefixes for matching
    prefixes = ["aws/", "openai/", "anthropic/"]
    for prefix in prefixes:
        if model_name.startswith(prefix):
            base_name = model_name[len(prefix):]
            # Try to find with various common prefixes
            for known_model in CONTEXT_LIMITS:
                if known_model.endswith(base_name) or base_name in known_model:
                    return known_model

    # Return as-is if no normalization worked
    return model_name


def get_context_limits(model_name: str) -> Dict[str, Any]:
    """
    Get context limits for a specific model.

    Args:
        model_name: The name of the model

    Returns:
        Dictionary containing input_limit, output_limit, total_limit, and threshold_percentage
    """
    # Normalize model name
    normalized_name = _normalize_model_name(model_name)

    # Get limits or use defaults
    limits = CONTEXT_LIMITS.get(normalized_name, DEFAULT_CONTEXT_LIMIT.copy())

    return limits


def get_threshold_token_count(model_name: str) -> int:
    """
    Get the token count threshold at which summarization should trigger.

    Args:
        model_name: The name of the model

    Returns:
        Token count threshold (input_limit * threshold_percentage - output_limit buffer)
    """
    limits = get_context_limits(model_name)

    # Calculate threshold: input_limit * threshold_percentage, minus output buffer
    threshold = int(limits["input_limit"] * limits["threshold_percentage"])

    # Reserve output token budget
    threshold -= limits["output_limit"]

    return max(threshold, 1000)  # At least 1000 tokens


def get_input_limit(model_name: str) -> int:
    """
    Get the input token limit for a model.

    Args:
        model_name: The name of the model

    Returns:
        Input token limit
    """
    limits = get_context_limits(model_name)
    return limits["input_limit"]


def get_output_limit(model_name: str) -> int:
    """
    Get the output token limit for a model.

    Args:
        model_name: The name of the model

    Returns:
        Output token limit
    """
    limits = get_context_limits(model_name)
    return limits["output_limit"]
