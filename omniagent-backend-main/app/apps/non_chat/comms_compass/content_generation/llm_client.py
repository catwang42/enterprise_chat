from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def extract_llm_usage(response: Any, model: str | None = None) -> dict[str, Any]:
    """Extract token usage and model name from any LangChain AIMessage response.

    Works across providers (OpenAI, Anthropic, Gemini, etc.) by checking
    ``usage_metadata`` (LangChain 0.2+ normalised field) then falling back to
    ``response_metadata['token_usage']`` for older OpenAI-format responses.
    The model name is read from ``response_metadata`` when available, with
    ``model`` used as a fallback.
    Returns zero counts if usage data is unavailable.
    """
    rm = getattr(response, "response_metadata", None) or {}
    resolved_model = (
        rm.get("model_name") or rm.get("model") or model or "unknown"
    )

    usage = getattr(response, "usage_metadata", None)
    if isinstance(usage, dict):
        return {
            "model": resolved_model,
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
        }
    tu = rm.get("token_usage") or rm.get("usage") or {}
    if tu:
        return {
            "model": resolved_model,
            "input_tokens": tu.get("prompt_tokens", 0),
            "output_tokens": tu.get("completion_tokens", 0),
            "total_tokens": tu.get("total_tokens", 0),
        }
    return {"model": resolved_model, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0}


def extract_llm_text(response: Any) -> str:
    """Extract plain text from a langchain AIMessage response.

    Handles both plain string ``content`` and the newer list-of-blocks
    format (``[{"type": "text", "text": "..."}]``).  Also strips common
    markdown code-fence wrappers that models add around JSON output.
    """
    content = getattr(response, "content", None)
    if content is None:
        content = str(response)

    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                parts.append(block.get("text", str(block)))
            elif isinstance(block, str):
                parts.append(block)
        content = "".join(parts)

    if not isinstance(content, str):
        content = str(content)

    content = content.strip()
    content = content.removeprefix("```json")
    content = content.removeprefix("```")
    content = content.removesuffix("```")
    return content.strip()


def get_comms_compass_api_key() -> str:
    from app.core.config import app_config

    return app_config.enterprisegpt_api_key or ""


def get_comms_compass_llm(
    temperature: float = 0.1,
    max_tokens: int = 4000,
    timeout: int = 600,
    model: str = "azure/gpt-5.1",
):
    from langchain_openai import ChatOpenAI

    from app.core.config import app_config

    api_key = get_comms_compass_api_key()
    base_url = (app_config.enterprisegpt_endpoint or "").rstrip("/")
    # ENTERPRISEGPT_ENDPOINT may already include /unified/v1 — strip it so we can
    # append it once ourselves and avoid a doubled path like /unified/v1/unified/v1/.
    base_url = base_url.removesuffix("/unified/v1")
    if not base_url:
        base_url = "https://public-api.enterprisegpt.managed.catwalk-k8s.stg-example.com"
    unified_base_url = base_url + "/unified/v1/"

    if not api_key:
        raise ValueError(
            "No API key for Comms Compass content generation. "
            "Configure ENTERPRISEGPT_API_KEY in secret.ini."
        )

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=unified_base_url,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )
