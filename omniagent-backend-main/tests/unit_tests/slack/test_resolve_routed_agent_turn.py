"""Unit tests for :func:`app.routes.slack._slack_resolve_routed_agent_turn`."""

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.unit_tests.slack.conftest import slack_test_app_config


@pytest.fixture(scope="module")
def slack_mod():
    """Load ``app.routes.slack`` with Slack/Bolt mocked (same pattern as mention handler tests)."""
    cached = sys.modules.pop("app.routes.slack", None)
    try:
        with (
            patch("app.core.config.app_config", slack_test_app_config()),
            patch("slack_bolt.async_app.AsyncApp", return_value=MagicMock()),
            patch("slack_bolt.adapter.fastapi.async_handler.AsyncSlackRequestHandler"),
        ):
            import app.routes.slack as mod

            yield mod
    finally:
        sys.modules.pop("app.routes.slack", None)
        if cached is not None:
            sys.modules["app.routes.slack"] = cached


@pytest.mark.asyncio
async def test_db_heal_loads_agent_from_session_and_writes_redis(slack_mod):
    """When Redis has session id but empty agent type, heal from DB and persist agent type."""
    mock_set_agent = AsyncMock()
    two_tiles = [
        {"agent_name": "cortana", "display_name": "C", "description": "c"},
        {"agent_name": "insights_generation", "display_name": "I", "description": "i"},
    ]
    with (
        patch.object(slack_mod, "_get_thread_agent_type", new_callable=AsyncMock, return_value=""),
        patch.object(slack_mod, "_get_thread_session", new_callable=AsyncMock, return_value="sess-db"),
        patch.object(slack_mod, "_resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
        patch.object(slack_mod, "_resolve_oidc_username", return_value="user@example.com"),
        patch.object(slack_mod.ConversationService, "get_session_app", return_value="cortana"),
        patch.object(slack_mod, "_set_thread_agent_type", mock_set_agent),
    ):
        out = await slack_mod._slack_resolve_routed_agent_turn(
            thread_ts="1.0",
            question_for_summary="hello",
            slack_user_id="U1",
            auth_session_id=None,
            client=AsyncMock(),
            channel_id="C1",
            thinking_ts=None,
            say=None,
        )

    assert out == ("cortana", [], "sess-db")
    mock_set_agent.assert_awaited_once_with("1.0", "cortana")


@pytest.mark.asyncio
async def test_session_redis_error_falls_back_to_insights(slack_mod, caplog):
    """When ``_get_thread_session`` returns ``None`` (Redis error), use insights with a warning."""
    caplog.set_level("WARNING")
    with (
        patch.object(slack_mod, "_get_thread_agent_type", new_callable=AsyncMock, return_value=""),
        patch.object(slack_mod, "_get_thread_session", new_callable=AsyncMock, return_value=None),
        patch.object(slack_mod, "_resolve_oidc_groups", new_callable=AsyncMock, return_value=["g"]),
        patch.object(slack_mod, "_resolve_oidc_username", return_value="user@example.com"),
    ):
        out = await slack_mod._slack_resolve_routed_agent_turn(
            thread_ts="9.9",
            question_for_summary="q",
            slack_user_id="U1",
            auth_session_id="oidc",
            client=AsyncMock(),
            channel_id="C1",
            thinking_ts=None,
            say=None,
        )

    assert out == ("insights_generation", ["g"], None)
    assert any("slack_routing degraded: _get_thread_session Redis error" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_new_thread_logs_when_thread_agent_type_redis_failed(slack_mod, caplog):
    """Partial Redis failure: session key ok, agent-type key errored (``None``)."""
    caplog.set_level("WARNING")
    cfg = slack_test_app_config()
    cfg.feature_slack_tile_llm_routing = 0

    two_tiles = [
        {"agent_name": "cortana", "display_name": "C", "description": "c"},
        {"agent_name": "insights_generation", "display_name": "I", "description": "i"},
    ]

    with (
        patch.object(slack_mod, "app_config", cfg),
        patch.object(slack_mod, "_get_thread_agent_type", new_callable=AsyncMock, return_value=None),
        patch.object(slack_mod, "_get_thread_session", new_callable=AsyncMock, return_value=""),
        patch.object(slack_mod, "_resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
        patch.object(slack_mod, "_resolve_oidc_username", return_value="user@example.com"),
        patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=two_tiles),
        patch(
            "app.utils.slack_tile_router.classify_message_to_tile",
            new_callable=AsyncMock,
            return_value="cortana",
        ),
        patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric"),
    ):
        out = await slack_mod._slack_resolve_routed_agent_turn(
            thread_ts="2.0",
            question_for_summary="route me",
            slack_user_id="U1",
            auth_session_id=None,
            client=AsyncMock(),
            channel_id="C1",
            thinking_ts=None,
            say=None,
        )

    assert out == ("cortana", [], "")
    assert any(
        "slack_routing degraded: thread_agent_type Redis error in new-thread branch" in r.message
        for r in caplog.records
    )
