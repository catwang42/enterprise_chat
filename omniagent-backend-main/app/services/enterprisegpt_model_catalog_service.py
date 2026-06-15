"""
EnterpriseGPT model catalog service for dynamic provider/model lists.

Fetches model inventory from EnterpriseGPT /models endpoint and maps it to
the providers used by the evals runner UI.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from urllib.parse import urlparse, urlunparse
from urllib.request import Request, urlopen

from app.core.config import app_config

logger = logging.getLogger(__name__)


class EnterpriseGPTModelCatalogService:
    """Cached access to EnterpriseGPT model catalog."""

    # Curated set of models supported for eval runner use.
    # We still fetch /models dynamically, but only expose this allowlist subset
    # when present in the current environment.
    _SUPPORTED_MODELS_BY_PROVIDER: dict[str, list[str]] = {
        "openai": [
            "gpt-5.4-pro",
            "gpt-5.4",
            "gpt-5.2",
            "gpt-5.1",
            "gpt-5",
            "gpt-5-mini",
            "gpt-5-nano",
            "gpt-4o",
            "gpt-4-turbo",
            "gpt-4o-mini",
        ],
        "anthropic": [
            "global.anthropic.claude-sonnet-4-6",
            "us.anthropic.claude-sonnet-4-6",
            "global.anthropic.claude-sonnet-4-5-20250929-v1:0",
            "us.anthropic.claude-sonnet-4-5-20250929-v1:0",
            "global.anthropic.claude-sonnet-4-20250514-v1:0",
            "us.anthropic.claude-sonnet-4-20250514-v1:0",
        ],
        "google": [
            "gemini-3.1-pro-preview",
            "gemini-3.1-flash-lite-preview",
            "gemini-3-flash-preview",
        ],
        "azure_ai": [
            "deepseek-r1",
            "azure_ai/deepseek-r1",
        ],
    }

    _cache_ttl_seconds = 120.0
    _cache_expires_at = 0.0
    _cached_models_by_provider: dict[str, list[str]] | None = None

    @classmethod
    def get_supported_models_by_provider(cls) -> dict[str, list[str]]:
        """Return static fallback list used when catalog endpoint is unavailable."""
        return {provider: list(models) for provider, models in cls._SUPPORTED_MODELS_BY_PROVIDER.items()}

    @classmethod
    def normalize_supported_model(
        cls,
        provider: str,
        requested_model: str | None,
        available_models: list[str] | None = None,
    ) -> str | None:
        """Return a supported model for the provider, falling back when needed."""
        normalized_provider = str(provider or "").strip()
        if not normalized_provider:
            return requested_model

        provider_models = [str(model).strip() for model in (available_models or []) if str(model).strip()]
        if not provider_models:
            provider_models = cls.get_supported_models_by_provider().get(normalized_provider, [])

        requested = str(requested_model or "").strip()
        if not provider_models:
            return requested or None

        if requested:
            available_set = set(provider_models)
            matched = cls._resolve_available_model_variant(normalized_provider, requested, available_set)
            if matched:
                return matched

            requested_variants = set(cls._candidate_variants(normalized_provider, requested))
            for candidate in provider_models:
                if requested_variants.intersection(cls._candidate_variants(normalized_provider, candidate)):
                    return candidate

        return provider_models[0]

    @classmethod
    async def get_models_by_provider(cls) -> dict[str, list[str]]:
        """Return provider -> model list from EnterpriseGPT catalog with short TTL cache."""
        now = time.monotonic()
        if cls._cached_models_by_provider is not None and now < cls._cache_expires_at:
            return {k: list(v) for k, v in cls._cached_models_by_provider.items()}

        fetched = await asyncio.to_thread(cls._fetch_models_by_provider)
        if fetched:
            cls._cached_models_by_provider = fetched
            cls._cache_expires_at = now + cls._cache_ttl_seconds
            return {k: list(v) for k, v in fetched.items()}

        return {}

    @classmethod
    def _fetch_models_by_provider(cls) -> dict[str, list[str]]:
        for url in cls._build_candidate_urls():
            payload = cls._fetch_models_payload(url)
            if not payload:
                continue

            models_by_provider = cls._parse_models_payload(payload)
            if models_by_provider:
                logger.info(
                    "Loaded EnterpriseGPT model catalog from %s (openai=%d anthropic=%d google=%d azure_ai=%d)",
                    url,
                    len(models_by_provider.get("openai", [])),
                    len(models_by_provider.get("anthropic", [])),
                    len(models_by_provider.get("google", [])),
                    len(models_by_provider.get("azure_ai", [])),
                )
                return models_by_provider

        logger.warning("Unable to load EnterpriseGPT model catalog from configured endpoints")
        return {}

    @classmethod
    def _build_candidate_urls(cls) -> list[str]:
        candidates = []
        for endpoint in (
            app_config.enterprisegpt_endpoint,
            app_config.openai_api_base,
            app_config.enterprisegpt_private_endpoint,
        ):
            models_url = cls._derive_models_url(endpoint)
            if models_url and models_url not in candidates:
                candidates.append(models_url)
        return candidates

    @staticmethod
    def _derive_models_url(endpoint: str) -> str | None:
        endpoint = str(endpoint or "").strip()
        if not endpoint:
            return None

        parsed = urlparse(endpoint)
        if not parsed.scheme or not parsed.netloc:
            return None

        path = (parsed.path or "").rstrip("/")
        known_suffixes = (
            "/aws/v1/messages",
            "/unified/v1/chat/completions",
            "/unified/v1",
            "/v1",
            "/google",
        )
        for suffix in known_suffixes:
            if path.endswith(suffix):
                path = path[: -len(suffix)]
                break

        models_path = f"{path}/models" if path else "/models"
        return urlunparse((parsed.scheme, parsed.netloc, models_path, "", "", ""))

    @classmethod
    def _fetch_models_payload(cls, url: str) -> dict | None:
        api_keys = [
            None,
            app_config.enterprisegpt_api_key,
            app_config.enterprisegpt_private_api_key_non_tracking,
            app_config.enterprisegpt_private_api_key,
        ]

        for api_key in api_keys:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

            request = Request(url, headers=headers)  # noqa: S310
            try:
                with urlopen(request, timeout=3) as response:  # noqa: S310
                    raw = response.read().decode("utf-8")
                payload = json.loads(raw)
            except Exception:  # noqa: BLE001
                continue

            if isinstance(payload, dict):
                return payload

        return None

    @classmethod
    def _parse_models_payload(cls, payload: dict) -> dict[str, list[str]]:
        raw_models = payload.get("models")
        if not isinstance(raw_models, list):
            raw_models = payload.get("data")
        if not isinstance(raw_models, list):
            return {}

        provider_models: dict[str, set[str]] = {
            "openai": set(),
            "anthropic": set(),
            "google": set(),
            "azure_ai": set(),
        }

        for item in raw_models:
            if not isinstance(item, dict):
                continue

            model_name = str(item.get("modelName") or item.get("id") or item.get("model") or "").strip()
            if not model_name:
                continue

            provider_hint = str(item.get("openAIAPIType") or item.get("provider") or "").strip().lower()
            provider = cls._map_provider(provider_hint, model_name)
            if not provider:
                continue
            if not cls._is_chat_capable_model(provider, model_name):
                continue

            provider_models[provider].add(model_name)

        normalized: dict[str, list[str]] = {}
        for provider, supported_models in cls._SUPPORTED_MODELS_BY_PROVIDER.items():
            available_models = provider_models.get(provider, set())
            selected: list[str] = []
            for preferred_model in supported_models:
                matched = cls._resolve_available_model_variant(provider, preferred_model, available_models)
                if matched and matched not in selected:
                    selected.append(matched)
            if selected:
                normalized[provider] = selected

        return normalized

    @staticmethod
    def _resolve_available_model_variant(
        provider: str,
        preferred_model: str,
        available_models: set[str],
    ) -> str | None:
        variants = EnterpriseGPTModelCatalogService._candidate_variants(provider, preferred_model)

        for variant in variants:
            if variant in available_models:
                return variant

        return None

    @staticmethod
    def _candidate_variants(provider: str, model_name: str) -> list[str]:
        variants = [model_name]

        if provider in {"openai", "google", "azure_ai"}:
            if "/" in model_name:
                variants.append(model_name.split("/", 1)[1])
            else:
                variants.append(f"{provider}/{model_name}")

        if provider == "anthropic":
            if model_name.startswith("aws/"):
                variants.append(model_name.removeprefix("aws/"))
            else:
                variants.append(f"aws/{model_name}")

        return variants

    @staticmethod
    def _map_provider(provider_hint: str, model_name: str) -> str | None:
        provider_hint = provider_hint.lower()
        model_lower = model_name.lower()

        if provider_hint == "openai":
            return "openai"
        if provider_hint == "google":
            return "google"
        if provider_hint == "azure_ai":
            return "azure_ai"
        if provider_hint in {"aws", "anthropic"}:
            if "claude" in model_lower or "anthropic" in model_lower:
                return "anthropic"
            return None

        if "claude" in model_lower or "anthropic" in model_lower:
            return "anthropic"
        if "gemini" in model_lower or model_lower.startswith("google/"):
            return "google"
        if model_lower.startswith("azure_ai/"):
            return "azure_ai"
        if model_lower.startswith("gpt") or model_lower.startswith("o1") or model_lower.startswith("o3"):
            return "openai"

        return None

    @staticmethod
    def _is_chat_capable_model(provider: str, model_name: str) -> bool:
        name = model_name.lower()

        if provider == "openai":
            blocked_terms = (
                "embedding",
                "whisper",
                "transcribe",
                "tts",
                "realtime",
                "audio-preview",
                "gpt-image",
            )
            return not any(term in name for term in blocked_terms)

        if provider == "google":
            blocked_terms = ("embedding", "tts")
            return not any(term in name for term in blocked_terms)

        return True
