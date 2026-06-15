"""Slack tile router: LLM-based classifier for routing Slack messages to the best tile.

Standalone utility — no Bolt/FastAPI imports.  Heavy app dependencies are loaded
lazily inside each function so this module can be imported without triggering config
loading (safe in unit tests without live config files).

Public API
----------
get_accessible_chat_tiles(username, groups) -> list[dict]
classify_message_to_tile(user_message, accessible_tiles, fallback, *, ...) -> str
route_slack_message(user_message, username, groups, fallback, *, ...) -> str
emit_slack_tile_routing_metric(result) -> None
"""

import asyncio
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Timeout exception helpers (imported at module level; no config chain)
# ---------------------------------------------------------------------------
try:
    import httpx as _httpx
    import openai as _openai

    _TIMEOUT_EXCEPTIONS = (asyncio.TimeoutError, _openai.APITimeoutError, _httpx.TimeoutException)
except ImportError:
    _TIMEOUT_EXCEPTIONS = (asyncio.TimeoutError,)


def _is_timeout(exc: BaseException) -> bool:
    """Return True for exception types that should trigger the secondary model attempt.

    Covers:
    - ``asyncio.TimeoutError`` — raised by ``asyncio.wait_for``
    - ``openai.APITimeoutError`` — raised by the OpenAI HTTP client
    - ``httpx.TimeoutException`` — surfaced by LangChain before ``asyncio.wait_for`` fires
    """
    return isinstance(exc, _TIMEOUT_EXCEPTIONS)


# ---------------------------------------------------------------------------
# Routing exclusion list
# ---------------------------------------------------------------------------

# Add agent_name strings for tiles that should never be offered via Slack routing
# (e.g. dev harness, staging-only, deprecated apps).  Reviewers should update
# this set when adding a new chat YAML that is not user-facing for Slack.
ROUTING_EXCLUDED_TILES: frozenset[str] = frozenset(
    {
        # example: "cortana_test",  # staging-only test tile
    }
)


# ---------------------------------------------------------------------------
# Telemetry
# ---------------------------------------------------------------------------

# Bounded label set for the `result` tag on `slack_tile_routing_outcomes`:
#   classified, short_circuit_single_tile, short_circuit_zero_tiles,
#   fallback_timeout_primary, fallback_timeout_secondary, fallback_error,
#   fallback_invalid_model_output, routing_disabled_flag,
#   routing_chat_update_failed  (last one emitted from slack.py via
#   :func:`emit_slack_tile_routing_metric`)


def emit_slack_tile_routing_metric(result: str) -> None:
    """Increment the ``slack_tile_routing_outcomes`` DogStatsD counter."""
    try:
        from datadog import statsd

        statsd.increment("slack_tile_routing_outcomes", tags=[f"result:{result}"])
    except Exception:
        logger.debug("Could not emit routing metric: result=%s", result)


# ---------------------------------------------------------------------------
# Accessible tile resolution
# ---------------------------------------------------------------------------


def get_accessible_chat_tiles(username: str, groups: list[str]) -> list[dict]:
    """Return accessible chat tiles for *username* / *groups*, sorted by ``agent_name``.

    Each entry is ``{"agent_name": str, "display_name": str, "description": str}``.
    Tiles in :data:`ROUTING_EXCLUDED_TILES` and tiles the user cannot view are excluded.
    Description falls back to display name when the app metadata has no description.
    """
    from app.agents.config.permissions import can_view_agent
    from app.apps.registry import portal_registry

    tiles = []
    for agent_name, app in portal_registry.get_chat_apps().items():
        if agent_name in ROUTING_EXCLUDED_TILES:
            continue
        if not can_view_agent(username, groups, agent_name):
            continue
        metadata = app.metadata
        display_name = metadata.app_name if metadata else agent_name
        description = (metadata.description if metadata else None) or display_name
        tiles.append(
            {
                "agent_name": agent_name,
                "display_name": display_name,
                "description": description,
            }
        )
    return sorted(tiles, key=lambda t: t["agent_name"])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _safe_default(accessible_tiles: list[dict], fallback: str) -> str:
    """Return *fallback* if it is accessible, otherwise the first tile (sorted order)."""
    names = {t["agent_name"] for t in accessible_tiles}
    if fallback in names:
        return fallback
    return accessible_tiles[0]["agent_name"]


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------


async def classify_message_to_tile(
    user_message: str,
    accessible_tiles: list[dict],
    fallback: str = "insights_generation",
    *,
    primary_model: str,
    fallback_model: str,
    routing_enabled: bool,
) -> str:
    """Classify *user_message* into the best-matching tile ``agent_name``.

    Never raises.  Short-circuits (no LLM) for 0/1-tile cases and when
    *routing_enabled* is ``False``.  On any error the safe default is returned:
    *fallback* if it is in *accessible_tiles*, otherwise the first sorted tile.

    Parameters
    ----------
    user_message:
        The raw Slack user message to classify.
    accessible_tiles:
        List of ``{"agent_name", "display_name", "description"}`` dicts as returned
        by :func:`get_accessible_chat_tiles`.
    fallback:
        Preferred default ``agent_name`` (used when the model cannot decide and on
        all error paths, provided it is in *accessible_tiles*).
    primary_model:
        Model ID to call first (e.g. ``"gpt-5-mini"``).
    fallback_model:
        Model ID to call when the primary times out (must differ from *primary_model*).
    routing_enabled:
        ``bool(app_config.feature_slack_tile_llm_routing)`` — when ``False`` the
        LLM is skipped and the safe default is returned immediately.
    """
    # --- 0 tiles: no chat access at all ----------------------------------
    if not accessible_tiles:
        emit_slack_tile_routing_metric("short_circuit_zero_tiles")
        return fallback

    # --- 1 tile: no classification needed --------------------------------
    if len(accessible_tiles) == 1:
        emit_slack_tile_routing_metric("short_circuit_single_tile")
        return accessible_tiles[0]["agent_name"]  # always this tile (Author decision #5)

    # --- Feature flag off: return safe default ---------------------------
    if not routing_enabled:
        emit_slack_tile_routing_metric("routing_disabled_flag")
        return _safe_default(accessible_tiles, fallback)

    # --- LLM classification path -----------------------------------------
    lower_to_actual = {t["agent_name"].lower(): t["agent_name"] for t in accessible_tiles}
    valid_names = set(lower_to_actual)
    safe = _safe_default(accessible_tiles, fallback)

    tile_list = "\n".join(
        f"- agent_name: {t['agent_name']} | display_name: {t['display_name']}"
        for t in accessible_tiles
    )
    system_prompt = (
        "You are a routing assistant. Given a user question, select the single most\n"
        "appropriate analytics tile from the list below.\n"
        "Respond with ONLY the agent_name value — no explanation, no punctuation.\n"
        f"If no tile is clearly relevant, respond with: {safe}\n\n"
        f"Tiles:\n{tile_list}"
    )

    async def _invoke(model: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage

        from app.llm.router import ModelRouter

        # HTTP client timeout=7 is advisory; asyncio.wait_for is the authoritative deadline.
        provider = ModelRouter.detect_provider_from_model_name(model)
        llm = ModelRouter.create_llm(
            provider=provider,
            openai_model=model,
            anthropic_model=model,
            google_model=model,
            azure_ai_model=model,
            temperature=0.0,
            timeout=7,
            max_tokens=50,
            use_non_tracking_gpt_key=True,
        )
        response = await asyncio.wait_for(
            llm.ainvoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_message)]
            ),
            timeout=7,
        )
        return response.content if hasattr(response, "content") else str(response)

    # Primary attempt
    raw: str | None = None
    try:
        raw = await _invoke(primary_model)
    except asyncio.CancelledError:
        raise  # external cancellation — do not swallow
    except BaseException as exc:
        if _is_timeout(exc):
            # Try secondary on primary timeout only
            emit_slack_tile_routing_metric("fallback_timeout_primary")
            try:
                raw = await _invoke(fallback_model)
            except asyncio.CancelledError:
                raise
            except BaseException as exc:
                if _is_timeout(exc):
                    emit_slack_tile_routing_metric("fallback_timeout_secondary")
                else:
                    emit_slack_tile_routing_metric("fallback_error")
                return safe
        else:
            # API error, auth error, connection error, etc. — skip secondary
            logger.warning(
                "slack_tile_routing primary model error (model=%s): %s: %s",
                primary_model,
                type(exc).__name__,
                exc,
            )
            emit_slack_tile_routing_metric("fallback_error")
            return safe

    # Validate model output
    if not raw:
        emit_slack_tile_routing_metric("fallback_invalid_model_output")
        return safe

    # Strip fenced markdown blocks and surrounding quotes/whitespace
    normalized = raw.strip()
    if normalized.startswith("```"):
        lines = normalized.splitlines()
        body_lines = lines[1:-1] if len(lines) > 2 else lines[1:]
        normalized = "\n".join(body_lines).strip()
    normalized = normalized.strip("\"'`").lower()

    if normalized in valid_names:
        emit_slack_tile_routing_metric("classified")
        return lower_to_actual[normalized]

    emit_slack_tile_routing_metric("fallback_invalid_model_output")
    return safe


# ---------------------------------------------------------------------------
# Public orchestrator
# ---------------------------------------------------------------------------


async def route_slack_message(
    user_message: str,
    username: str,
    groups: list[str],
    fallback: str = "insights_generation",
    *,
    primary_model: str,
    fallback_model: str,
    routing_enabled: bool,
) -> str:
    """Route *user_message* to the best tile ``agent_name``.  Never raises.

    Thin orchestrator: calls :func:`get_accessible_chat_tiles` then
    :func:`classify_message_to_tile`, forwarding all arguments.

    The caller (``slack.py``) should call :func:`get_accessible_chat_tiles`
    independently to check for the zero-tile case before using this return value
    for routing — see the zero-tile contract in the plan doc.
    """
    try:
        accessible_tiles = get_accessible_chat_tiles(username, groups)
        return await classify_message_to_tile(
            user_message,
            accessible_tiles,
            fallback,
            primary_model=primary_model,
            fallback_model=fallback_model,
            routing_enabled=routing_enabled,
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Unexpected error in route_slack_message for user %s", username)
        emit_slack_tile_routing_metric("fallback_error")
        return fallback
