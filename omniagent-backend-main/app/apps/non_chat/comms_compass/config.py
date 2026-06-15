"""Central configuration for the Energon (Marketing AI) pipeline.

All operational parameters are sourced from YAML at startup:
  app/apps/non_chat/configs/Marketing AI.yaml — single file; former
  ``Marketing AI.staging.yaml`` / ``Marketing AI.production.yaml`` deltas are merged in.
Values in this module are last-resort fallbacks only — they should never be
reached in a correctly configured environment.

Usage::

    from app.apps.non_chat.comms_compass.config import ContentGeneratorConfig
    llm = get_comms_compass_llm(
        model=ContentGeneratorConfig.MODEL,
        temperature=ContentGeneratorConfig.TEMPERATURE,
    )
"""

from __future__ import annotations

# Must match the YAML filename stem (``Marketing AI.yaml``).
_MARKETING_AI_NON_CHAT_CONFIG = "Marketing AI"


def _energon(section: str) -> dict:
    """Return the ``energon.<section>`` dict from the loaded YAML config.

    Safe to call at module import time — falls back to ``{}`` if the config
    is unavailable so that all class defaults kick in instead.
    """
    try:
        from app.apps.loader import config_loader
        cfg = config_loader.load_non_chat_app_config(_MARKETING_AI_NON_CHAT_CONFIG)
        if cfg and cfg.agent_settings:
            return cfg.agent_settings.get("energon", {}).get(section, {})
    except Exception:
        pass
    return {}


class DataAgentConfig:
    _c = _energon("data_agent")
    LOOKBACK_MONTHS: int = _c.get("lookback_months", 5)
    PRESTO_ROW_LIMIT: int = _c.get("presto_row_limit", 50000)
    PRESTO_QUERY_TIMEOUT: float = float(_c.get("presto_query_timeout", 300))


class CommsEngagementAgentConfig:
    _c = _energon("comms_engagement_agent")
    MODEL: str = _c.get("model", "azure/gpt-5.1")
    TEMPERATURE: float = float(_c.get("temperature", 0.2))
    MAX_TOKENS: int = int(_c.get("max_tokens", 4000))
    TIMEOUT: int = int(_c.get("timeout", 120))


class InsightsSynthesisAgentConfig:
    _c = _energon("insights_synthesis_agent")
    _cc = _c.get("contradiction_check", {})
    _nc = _c.get("narrative", {})

    CONTRADICTION_MODEL: str = _cc.get("model", "gpt-5.1")
    CONTRADICTION_TEMPERATURE: float = float(_cc.get("temperature", 0.3))
    CONTRADICTION_MAX_TOKENS: int = int(_cc.get("max_tokens", 1000))
    CONTRADICTION_TIMEOUT: int = int(_cc.get("timeout", 60))

    NARRATIVE_MODEL: str = _nc.get("model", "gpt-5.1")
    NARRATIVE_TEMPERATURE: float = float(_nc.get("temperature", 0.3))
    NARRATIVE_MAX_TOKENS: int = int(_nc.get("max_tokens", 2000))
    NARRATIVE_TIMEOUT: int = int(_nc.get("timeout", 60))


class AmplifyAgentConfig:
    _c = _energon("amplify_agent")
    MIN_CONTENT_THRESHOLD: int = int(_c.get("min_content_threshold", 7))
    TOP_SCALE_UP_COUNT: int = int(_c.get("top_scale_up_count", 4))
    MAX_SUCCESS_PATTERNS: int = int(_c.get("max_success_patterns", 3))


class BoostAgentConfig:
    _c = _energon("boost_agent")
    MIN_CONTENT_THRESHOLD: int = int(_c.get("min_content_threshold", 7))
    # 0 in YAML means "no limit" — represented as None in Python
    _top_raw = _c.get("top_n_winning_combos_per_segment", 10)
    TOP_N_WINNING_COMBOS_PER_SEGMENT: int | None = int(_top_raw) if _top_raw else None


class ContinueAgentConfig:
    _c = _energon("continue_agent")
    MIN_CONTENT_THRESHOLD: int = int(_c.get("min_content_threshold", 7))
    MAX_SUCCESS_PATTERNS: int = int(_c.get("max_success_patterns", 3))
    TOP_PCT_FOR_PATTERN_EXTRACTION: float = float(_c.get("top_pct_for_pattern_extraction", 90))
    MAX_ROWS_FOR_PATTERN_EXTRACTION: int = int(_c.get("max_rows_for_pattern_extraction", 50))
    # 0 in YAML means "no limit" — represented as None in Python
    _top_raw = _c.get("top_n_winning_combos", 10)
    TOP_N_WINNING_COMBOS: int | None = int(_top_raw) if _top_raw else None


class DeprioritiseAgentConfig:
    _c = _energon("deprioritise_agent")
    MIN_CONTENT_THRESHOLD: int = int(_c.get("min_content_threshold", 7))
    MAX_PITFALLS: int = int(_c.get("max_pitfalls", 2))
    SAMPLE_MIN: int = int(_c.get("sample_min", 10))
    SAMPLE_MAX: int = int(_c.get("sample_max", 20))


class ContentGeneratorConfig:
    _c = _energon("content_generator")
    MODEL: str = _c.get("model", "azure/gpt-5.1")
    TEMPERATURE: float = float(_c.get("temperature", 0.1))
    MAX_TOKENS: int = int(_c.get("max_tokens", 4000))
    TIMEOUT: int = int(_c.get("timeout", 600))
    NUM_VARIANTS: int = int(_c.get("num_variants", 3))
    MAX_ATTEMPTS: int = int(_c.get("max_attempts", 3))


class ScatterPlotConfig:
    _c = _energon("scatter_plot")
    # YAML may supply "p10" (str) or a fixed cutoff (int/float).
    MIN_SENT_VOLUME: str | int | float = _c.get("min_sent_volume", "p10")
    MIN_OPENED_VOLUME: str | int | float = _c.get("min_opened_volume", "p10")


class ReportConfig:
    _c = _energon("report")
    MODEL: str = _c.get("model", "azure/gpt-5.1")
    TEMPERATURE: float = float(_c.get("temperature", 0.3))
    MAX_TOKENS: int = int(_c.get("max_tokens", 4000))
    TIMEOUT: int = int(_c.get("timeout", 120))
    GENERATE_AI_VARIANTS: bool = bool(_c.get("generate_ai_variants", False))
    BOOST_COMBOS_PER_SEGMENT: int = BoostAgentConfig.TOP_N_WINNING_COMBOS_PER_SEGMENT or 10
    MAX_CONTINUE_AI_FORMULAS: int = ContinueAgentConfig.TOP_N_WINNING_COMBOS or 10
    VARIANTS_TO_GENERATE: int = max(1, min(10, int(_c.get("variants_to_generate", 3))))
    CONTENT_STATUS_FULL_THRESHOLD: int = int(_c.get("content_status_full_threshold", 10))
    CONTENT_STATUS_LIMITED_THRESHOLD: int = int(_c.get("content_status_limited_threshold", 3))
