"""Unit tests for the Slack app_mention event handler.

The handler is registered via @_bolt_app.event(...) at module load time, which only
runs when slack_bot_token is configured.  This module reloads app.routes.slack with a
patched app_config (so the token check passes) and a fake Bolt app that captures the
decorated handler functions for direct testing.
"""

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.unit_tests.slack.conftest import slack_test_app_config


def _make_fake_bolt_app(event_registry: dict, action_registry: dict) -> MagicMock:
    """Return a mock Bolt app whose decorators capture registered handler functions."""
    app = MagicMock()
    app.event = lambda name: (lambda f: (event_registry.__setitem__(name, f) or f))
    app.action = lambda name: (lambda f: (action_registry.__setitem__(name, f) or f))
    return app


@pytest.fixture(scope="module")
def slack_handlers():
    """Reload app.routes.slack with mocked Slack credentials and yield its handler registry."""
    event_registry: dict = {}
    action_registry: dict = {}
    fake_bolt = _make_fake_bolt_app(event_registry, action_registry)

    cached_module = sys.modules.pop("app.routes.slack", None)
    try:
        with (
            patch("app.core.config.app_config", slack_test_app_config()),
            patch("slack_bolt.async_app.AsyncApp", return_value=fake_bolt),
            patch("slack_bolt.adapter.fastapi.async_handler.AsyncSlackRequestHandler"),
        ):
            import app.routes.slack  # noqa: F401 — triggers module-level _create_bolt_app()

            yield event_registry, action_registry
    finally:
        sys.modules.pop("app.routes.slack", None)
        if cached_module is not None:
            sys.modules["app.routes.slack"] = cached_module


def _mention_event(text: str = "<@U001> hello", user: str = "U999") -> dict:
    return {"ts": "111.222", "thread_ts": "111.222", "channel": "C123", "text": text, "user": user}


class TestHandleAppMention:
    @pytest.mark.asyncio
    async def test_app_mention_ignored_in_production(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_say = AsyncMock()
        event = _mention_event(text="<@U001> hello world")

        with patch("app.routes.slack.app_config.is_prod", return_value=True):
            await handler(event=event, client=mock_client, say=mock_say)

        mock_say.assert_not_awaited()
        mock_client.chat_postEphemeral.assert_not_awaited()
        mock_client.chat_postMessage.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_empty_input_sends_greeting(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_say = AsyncMock()
        event = _mention_event(text="<@U001>")  # nothing after the mention

        await handler(event=event, client=AsyncMock(), say=mock_say)

        mock_say.assert_awaited_once()
        assert "insights" in mock_say.call_args.kwargs["text"].lower()

    @pytest.mark.asyncio
    async def test_no_oidc_session_sends_ephemeral_link(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        event = _mention_event(text="<@U001> how many orders last week")

        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value=None),
            patch("app.routes.slack.generate_slack_link_token", return_value="tok-abc"),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_client.chat_postEphemeral.assert_awaited_once()
        call_kwargs = mock_client.chat_postEphemeral.call_args.kwargs
        assert call_kwargs["user"] == "U999"
        assert "tok-abc" in call_kwargs["text"]

    @pytest.mark.asyncio
    async def test_ephemeral_failure_falls_back_to_say(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postEphemeral.side_effect = Exception("api error")
        mock_say = AsyncMock()
        event = _mention_event(text="<@U001> query")

        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value=None),
            patch("app.routes.slack.generate_slack_link_token", return_value="tok-xyz"),
        ):
            await handler(event=event, client=mock_client, say=mock_say)

        mock_say.assert_awaited_once()
        assert "tok-xyz" in mock_say.call_args.kwargs["text"]

    @pytest.mark.asyncio
    async def test_successful_agent_call_updates_thinking_message(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> show me GMV last week")

        mock_sync = AsyncMock()
        _single_tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._call_agent", return_value=("GMV was $1M", "sess-456", [], "")),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.routes.slack._sync_slack_session", mock_sync),
            patch("app.routes.slack._resolve_oidc_username", return_value="test.user"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_single_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_client.chat_update.assert_awaited_once()
        update_kwargs = mock_client.chat_update.call_args.kwargs
        assert update_kwargs["ts"] == "999.000"
        assert "GMV" in update_kwargs["text"]

        # OmniAgent deep-link posted as a visible thread message after the main response
        # (chat_postMessage called twice: once for thinking placeholder, once for omniagent link)
        assert mock_client.chat_postMessage.await_count == 2
        omniagent_kwargs = mock_client.chat_postMessage.call_args.kwargs  # last call
        assert "sess-456" in omniagent_kwargs["text"]

        # _sync_slack_session must be called with the OIDC username so the
        # conversation appears under the correct account in the web frontend.
        mock_sync.assert_called_once()
        sync_args = mock_sync.call_args
        assert sync_args.args[0] == "sess-456"              # new_session_id
        assert sync_args.args[1] == "test.user"             # OIDC username, not "slack:U999"
        assert sync_args.args[2] == "show me GMV last week"  # clean_question
        assert sync_args.kwargs["context_items"] == []

    @pytest.mark.asyncio
    async def test_agent_error_replaces_thinking_with_error_message(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "888.000"}
        event = _mention_event(text="<@U001> query that fails")

        _single_tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._call_agent", side_effect=RuntimeError("agent down")),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_single_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_client.chat_update.assert_awaited_once()
        update_text = mock_client.chat_update.call_args.kwargs["text"]
        assert "wrong" in update_text.lower() or "error" in update_text.lower()

    @pytest.mark.asyncio
    async def test_no_thinking_ts_falls_back_to_say_on_success(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.side_effect = Exception("rate limited")
        mock_say = AsyncMock()
        event = _mention_event(text="<@U001> top merchants")

        mock_sync = AsyncMock()
        _single_tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._call_agent", return_value=("Top merchant: A", "sess-789", [], "")),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_single_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.routes.slack._sync_slack_session", mock_sync),
            patch("app.routes.slack._resolve_oidc_username", return_value="test.user"),
        ):
            await handler(event=event, client=mock_client, say=mock_say)

        mock_say.assert_awaited()
        assert "Top merchant" in mock_say.call_args.kwargs["text"]

        # OmniAgent deep-link attempted via chat_postMessage (fails silently — all postMessage calls raise)
        assert mock_client.chat_postMessage.await_count == 2

        mock_sync.assert_called_once()
        assert mock_sync.call_args.args[1] == "test.user"  # OIDC username
        assert mock_sync.call_args.kwargs["context_items"] == []

    @pytest.mark.asyncio
    async def test_no_thinking_ts_falls_back_to_say_on_error(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.side_effect = Exception("rate limited")
        mock_say = AsyncMock()
        event = _mention_event(text="<@U001> failing query")

        _single_tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._call_agent", side_effect=RuntimeError("boom")),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_single_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
        ):
            await handler(event=event, client=mock_client, say=mock_say)

        mock_say.assert_awaited()
        assert "wrong" in mock_say.call_args.kwargs["text"].lower()

    @pytest.mark.asyncio
    async def test_long_reply_text_truncated_to_limit(self, slack_handlers):
        """chat_update text= must be ≤ _SLACK_CHAT_UPDATE_TEXT_LIMIT even when the raw reply is very long."""
        import app.routes.slack as slack_mod

        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> tell me everything")

        long_reply = "This is a very long reply. " * 300  # ~8100 chars
        _single_tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._call_agent", return_value=(long_reply, "sess-456", [], "")),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.routes.slack._sync_slack_session", AsyncMock()),
            patch("app.routes.slack._resolve_oidc_username", return_value="test.user"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_single_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_client.chat_update.assert_awaited_once()
        update_text = mock_client.chat_update.call_args.kwargs["text"]
        assert len(update_text) <= slack_mod._SLACK_CHAT_UPDATE_TEXT_LIMIT

    @pytest.mark.asyncio
    async def test_chat_update_failure_falls_back_to_say(self, slack_handlers):
        """If _safe_chat_update raises, say() delivers the response without blocks."""
        import app.routes.slack as slack_mod

        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        mock_say = AsyncMock()
        event = _mention_event(text="<@U001> tell me something")

        _single_tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._call_agent", return_value=("Actual response", "sess-456", [], "")),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.routes.slack._sync_slack_session", AsyncMock()),
            patch("app.routes.slack._resolve_oidc_username", return_value="test.user"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_single_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._safe_chat_update", side_effect=Exception("simulated chat_update failure")),
        ):
            await handler(event=event, client=mock_client, say=mock_say)

        # say() must be called with the actual response text and no blocks kwarg
        say_calls = [c for c in mock_say.await_args_list if "Actual response" in (c.kwargs.get("text") or "")]
        assert len(say_calls) >= 1
        fallback_kwargs = say_calls[0].kwargs
        assert len(fallback_kwargs["text"]) <= slack_mod._SLACK_CHAT_UPDATE_TEXT_LIMIT
        assert "blocks" not in fallback_kwargs

    @pytest.mark.asyncio
    async def test_routing_chat_update_failed_emits_metric(self, slack_handlers):
        """routing_chat_update_failed metric is emitted when the routing-line chat.update fails.

        The handler must not crash: it continues to call the agent and falls back
        to say() when the final response chat.update also fails.
        """
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        # Thinking placeholder succeeds so thinking_ts is set
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        # All chat_update calls fail (covers both routing update and final response update)
        mock_client.chat_update.side_effect = Exception("rate limited")
        mock_say = AsyncMock()
        event = _mention_event(text="<@U001> route this analytics question")

        _two_tiles = [
            {"agent_name": "cortana", "display_name": "Cortana", "description": "Cortana"},
            {"agent_name": "insights_generation", "display_name": "Insights Lab", "description": "Insights Lab"},
        ]

        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_username", return_value="user@example.com"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=_two_tiles,
            ),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="cortana",
            ),
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch("app.routes.slack._call_agent", return_value=("Answer", "sess-456", [], "")),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._sync_slack_session", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.apps.registry.portal_registry.get_app", return_value=None),
            patch("app.routes.slack.agent_service.get_display_name", return_value="Cortana"),
        ):
            await handler(event=event, client=mock_client, say=mock_say)

        # Routing metric was emitted for the failing routing-line chat.update
        mock_emit.assert_any_call("routing_chat_update_failed")
        # Handler did not crash — say() was used as the final fallback
        mock_say.assert_awaited()

    @pytest.mark.asyncio
    async def test_zero_tiles_emits_short_circuit_metric(self, slack_handlers):
        """Zero accessible tiles must emit short_circuit_zero_tiles before returning."""
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> show me GMV")

        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_username", return_value="user@example.com"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=[],  # zero accessible tiles
            ),
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_emit.assert_called_once_with("short_circuit_zero_tiles")

    @pytest.mark.asyncio
    async def test_existing_thread_skips_classification(self, slack_handlers):
        """Thread with Redis session + agent type must not call the tile classifier."""
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> follow up")

        mock_classify = AsyncMock(return_value="cortana")
        mock_call = AsyncMock(return_value=("ok", "sess-new", [], ""))
        _two_tiles = [
            {"agent_name": "cortana", "display_name": "Cortana", "description": "c"},
            {"agent_name": "insights_generation", "display_name": "Insights Lab", "description": "i"},
        ]

        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-oidc"),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value="sess-existing"),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value="cortana"),
            patch("app.routes.slack._resolve_oidc_username", return_value="user@example.com"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=["g1"]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_two_tiles),
            patch("app.utils.slack_tile_router.classify_message_to_tile", mock_classify),
            patch("app.routes.slack._call_agent", mock_call),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.routes.slack._sync_slack_session", new_callable=AsyncMock),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_classify.assert_not_awaited()
        mock_call.assert_awaited_once()
        assert mock_call.await_args.kwargs["agent_type"] == "cortana"
        assert mock_call.await_args.kwargs["groups"] == ["g1"]

    @pytest.mark.asyncio
    async def test_new_thread_classifies_and_announces_routing(self, slack_handlers):
        """Non-default tile triggers chat.update on the thinking message with routing copy."""
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> route me to cortana")

        mock_app = MagicMock()
        mock_app.get_app_name.return_value = "Cortana"

        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_username", return_value="user@example.com"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=[
                    {"agent_name": "cortana", "display_name": "Cortana", "description": "c"},
                    {"agent_name": "insights_generation", "display_name": "Insights Lab", "description": "i"},
                ],
            ),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="cortana",
            ),
            patch("app.routes.slack._call_agent", return_value=("Answer", "sess-456", [], "")),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._sync_slack_session", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.apps.registry.portal_registry.get_app", return_value=mock_app),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        routing_updates = [
            c
            for c in mock_client.chat_update.await_args_list
            if c and (c.kwargs.get("text") or "").find("_Routing to Cortana") >= 0
        ]
        assert len(routing_updates) >= 1

    @pytest.mark.asyncio
    async def test_insights_lab_routing_no_announcement(self, slack_handlers):
        """Default Insights tile must not merge a routing line into the thinking message."""
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> generic question")

        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_username", return_value="user@example.com"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=[
                    {"agent_name": "cortana", "display_name": "Cortana", "description": "c"},
                    {"agent_name": "insights_generation", "display_name": "Insights Lab", "description": "i"},
                ],
            ),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._call_agent", return_value=("Answer", "sess-456", [], "")),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._sync_slack_session", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        for call in mock_client.chat_update.await_args_list:
            text = (call.kwargs.get("text") or "") if call else ""
            assert "_Routing to" not in text

    @pytest.mark.asyncio
    async def test_resolve_oidc_groups_called_with_auth_session_id(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> hello")

        mock_resolve = AsyncMock(return_value=["group-a"])
        mock_call = AsyncMock(return_value=("Hi", "sess-456", [], ""))
        _tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]

        with (
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._resolve_oidc_groups", mock_resolve),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_username", return_value="user@example.com"),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._call_agent", mock_call),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
            patch("app.routes.slack._sync_slack_session", new_callable=AsyncMock),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_resolve.assert_awaited_once_with("sess-123")
        mock_call.assert_awaited_once()
        assert mock_call.await_args.kwargs["groups"] == ["group-a"]

    @pytest.mark.asyncio
    async def test_routing_failure_falls_back_silently(self, slack_handlers):
        """Invalid LLM output yields safe default tile; handler still runs the agent."""
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> nonsense routing")

        cfg = slack_test_app_config()
        cfg.feature_slack_tile_llm_routing = 1

        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content="not_a_real_tile_name"))

        mock_call = AsyncMock(return_value=("Fallback answer", "sess-456", [], ""))
        _two_tiles = [
            {"agent_name": "cortana", "display_name": "Cortana", "description": "c"},
            {"agent_name": "insights_generation", "display_name": "Insights Lab", "description": "i"},
        ]

        with (
            patch("app.routes.slack.app_config", cfg),
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_username", return_value="user@example.com"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_two_tiles),
            patch("app.llm.unified_provider.UnifiedProvider.create_unified_llm", return_value=mock_llm),
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric"),
            patch("app.routes.slack._call_agent", mock_call),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._sync_slack_session", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_call.assert_awaited_once()
        assert mock_call.await_args.kwargs["agent_type"] == "insights_generation"
        routing_updates = [
            c
            for c in mock_client.chat_update.await_args_list
            if c and "_Routing to" in (c.kwargs.get("text") or "")
        ]
        assert routing_updates == []

    @pytest.mark.asyncio
    async def test_feature_flag_off_passes_routing_disabled_to_classifier(self, slack_handlers):
        """Flag 0 must call classify with routing_enabled=False (no LLM path inside router)."""
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _mention_event(text="<@U001> question")

        mock_classify = AsyncMock(return_value="insights_generation")
        _two_tiles = [
            {"agent_name": "cortana", "display_name": "Cortana", "description": "c"},
            {"agent_name": "insights_generation", "display_name": "Insights Lab", "description": "i"},
        ]

        with (
            patch("app.routes.slack.app_config.feature_slack_tile_llm_routing", 0),
            patch("app.routes.slack.get_oidc_session_for_slack_user", return_value="sess-123"),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_username", return_value="user@example.com"),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_two_tiles),
            patch("app.utils.slack_tile_router.classify_message_to_tile", mock_classify),
            patch("app.routes.slack._call_agent", return_value=("Ans", "sess-456", [], "")),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._sync_slack_session", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", return_value=[]),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_classify.assert_awaited_once()
        assert mock_classify.await_args.kwargs["routing_enabled"] is False


# ---------------------------------------------------------------------------
# _answer_pending_slack_question
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pending_slack_module():
    """Load app.routes.slack with mocked Slack credentials (no Bolt needed)."""
    cached = sys.modules.pop("app.routes.slack", None)
    try:
        with (
            patch("app.core.config.app_config", slack_test_app_config()),
            patch("slack_bolt.async_app.AsyncApp"),
            patch("slack_bolt.adapter.fastapi.async_handler.AsyncSlackRequestHandler"),
        ):
            import app.routes.slack as mod
            yield mod
    finally:
        sys.modules.pop("app.routes.slack", None)
        if cached is not None:
            sys.modules["app.routes.slack"] = cached


# ---------------------------------------------------------------------------
# _safe_chat_update
# ---------------------------------------------------------------------------


class TestSafeChatUpdate:
    @pytest.mark.asyncio
    async def test_success_passes_through(self, pending_slack_module):
        mock_client = AsyncMock()
        await pending_slack_module._safe_chat_update(
            mock_client, channel="C1", ts="1.0", text="hello", blocks=[{"type": "markdown", "text": "hello"}]
        )
        mock_client.chat_update.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_msg_too_long_retries_without_blocks(self, pending_slack_module):
        from slack_sdk.errors import SlackApiError

        too_long_resp = MagicMock()
        too_long_resp.get.return_value = "msg_too_long"
        too_long_exc = SlackApiError("msg_too_long", too_long_resp)

        mock_client = AsyncMock()
        mock_client.chat_update.side_effect = [too_long_exc, None]

        await pending_slack_module._safe_chat_update(
            mock_client, channel="C1", ts="1.0", text="hello", blocks=[{"type": "markdown", "text": "x" * 20000}]
        )

        assert mock_client.chat_update.await_count == 2
        # Second call must clear blocks (blocks=[])
        second_call_kwargs = mock_client.chat_update.call_args_list[1].kwargs
        assert second_call_kwargs.get("blocks") == []

    @pytest.mark.asyncio
    async def test_invalid_blocks_retries_without_blocks(self, pending_slack_module):
        from slack_sdk.errors import SlackApiError

        invalid_resp = MagicMock()
        invalid_resp.get.return_value = "invalid_blocks"
        invalid_exc = SlackApiError("invalid_blocks", invalid_resp)

        mock_client = AsyncMock()
        mock_client.chat_update.side_effect = [invalid_exc, None]

        await pending_slack_module._safe_chat_update(
            mock_client, channel="C1", ts="1.0", text="hello", blocks=[{"type": "markdown", "text": "x" * 4000}]
        )

        assert mock_client.chat_update.await_count == 2
        second_call_kwargs = mock_client.chat_update.call_args_list[1].kwargs
        assert second_call_kwargs.get("blocks") == []

    @pytest.mark.asyncio
    async def test_other_errors_propagate(self, pending_slack_module):
        mock_client = AsyncMock()
        mock_client.chat_update.side_effect = RuntimeError("network error")

        with pytest.raises(RuntimeError, match="network error"):
            await pending_slack_module._safe_chat_update(
                mock_client, channel="C1", ts="1.0", text="hello", blocks=[]
            )


class TestPostOmniAgentLink:
    @pytest.mark.asyncio
    async def test_posts_message_when_configured(self, pending_slack_module):
        mock_client = AsyncMock()
        pending_slack_module.app_config.frontend_url = "https://omniagent.example.com"

        with (
            patch("app.apps.registry.portal_registry.get_app", return_value=None),
            patch("app.routes.slack.agent_service.get_display_name", return_value="Insights Lab"),
        ):
            await pending_slack_module._post_omniagent_link(mock_client, "C123", "U999", "111.222", "sess-abc")

        mock_client.chat_postMessage.assert_awaited_once()
        kwargs = mock_client.chat_postMessage.call_args.kwargs
        assert kwargs["channel"] == "C123"
        assert kwargs["thread_ts"] == "111.222"
        assert "omniagent.example.com" in kwargs["text"]
        blocks = kwargs["blocks"]
        assert blocks[0]["type"] == "context"
        elem_text = blocks[0]["elements"][0]["text"]
        assert "View on OmniAgent - Insights Lab" in elem_text
        assert "sess-abc" in elem_text
        assert "omniagent.example.com" in elem_text

    @pytest.mark.asyncio
    async def test_tile_name_in_link_text(self, pending_slack_module):
        mock_client = AsyncMock()
        pending_slack_module.app_config.frontend_url = "https://omniagent.example.com"

        with (
            patch("app.apps.registry.portal_registry.get_app", return_value=None),
            patch("app.routes.slack.agent_service.get_display_name", return_value="My Tile") as mock_gdn,
        ):
            await pending_slack_module._post_omniagent_link(mock_client, "C123", "U999", "111.222", "sess-abc")

        mock_gdn.assert_called_once_with("insights_generation")
        kwargs = mock_client.chat_postMessage.call_args.kwargs
        blocks = kwargs["blocks"]
        assert blocks[0]["type"] == "context"
        elem_text = blocks[0]["elements"][0]["text"]
        assert "View on OmniAgent - My Tile" in elem_text

    @pytest.mark.asyncio
    async def test_tile_name_fallback_when_get_display_name_returns_none(self, pending_slack_module):
        mock_client = AsyncMock()
        pending_slack_module.app_config.frontend_url = "https://omniagent.example.com"

        with (
            patch("app.apps.registry.portal_registry.get_app", return_value=None),
            patch("app.routes.slack.agent_service.get_display_name", return_value=None),
        ):
            await pending_slack_module._post_omniagent_link(mock_client, "C123", "U999", "111.222", "sess-abc")

        kwargs = mock_client.chat_postMessage.call_args.kwargs
        blocks = kwargs["blocks"]
        assert blocks[0]["type"] == "context"
        elem_text = blocks[0]["elements"][0]["text"]
        assert "View on OmniAgent - Insights Lab" in elem_text

    @pytest.mark.asyncio
    async def test_no_op_when_no_frontend_url(self, pending_slack_module):
        mock_client = AsyncMock()
        pending_slack_module.app_config.frontend_url = ""

        await pending_slack_module._post_omniagent_link(mock_client, "C123", "U999", "111.222", "sess-abc")

        mock_client.chat_postMessage.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_op_when_no_session_id(self, pending_slack_module):
        mock_client = AsyncMock()
        pending_slack_module.app_config.frontend_url = "https://omniagent.example.com"

        await pending_slack_module._post_omniagent_link(mock_client, "C123", "U999", "111.222", "")

        mock_client.chat_postMessage.assert_not_called()

    @pytest.mark.asyncio
    async def test_api_failure_silently_ignored(self, pending_slack_module):
        mock_client = AsyncMock()
        mock_client.chat_postMessage.side_effect = Exception("api error")
        pending_slack_module.app_config.frontend_url = "https://omniagent.example.com"

        # Must not propagate the exception
        await pending_slack_module._post_omniagent_link(mock_client, "C123", "U999", "111.222", "sess-abc")


class TestAnswerPendingSlackQuestion:
    @pytest.mark.asyncio
    async def test_no_bot_token_returns_early(self, pending_slack_module):
        pending_slack_module.app_config.slack_bot_token = None
        # Should return without doing anything
        await pending_slack_module._answer_pending_slack_question(
            "U123", "sess-auth", "C123", "111.222", "hello"
        )
        # If we reach here without error, the guard worked

    @pytest.mark.asyncio
    async def test_success_updates_thinking_message(self, pending_slack_module):
        mock_slack_client = AsyncMock()
        mock_slack_client.chat_postMessage.return_value = {"ts": "999.000"}
        mock_sync = AsyncMock()

        pending_slack_module.app_config.slack_bot_token = "xoxb-test"

        _tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("slack_sdk.web.async_client.AsyncWebClient", return_value=mock_slack_client),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._call_agent", return_value=("The answer", "sess-new", [], "")),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._resolve_oidc_username", return_value="alice"),
            patch("app.routes.slack._sync_slack_session", mock_sync),
        ):
            await pending_slack_module._answer_pending_slack_question(
                "U123", "sess-auth", "C123", "111.222", "what is GMV"
            )

        mock_slack_client.chat_update.assert_awaited_once()
        assert "answer" in mock_slack_client.chat_update.call_args.kwargs["text"].lower()

        # OmniAgent deep-link posted as a visible thread message after the main response
        # (chat_postMessage called twice: once for thinking placeholder, once for omniagent link)
        assert mock_slack_client.chat_postMessage.await_count == 2
        omniagent_kwargs = mock_slack_client.chat_postMessage.call_args.kwargs  # last call
        assert "sess-new" in omniagent_kwargs["text"]

        # _sync_slack_session called with OIDC username
        mock_sync.assert_called_once()
        assert mock_sync.call_args.args[1] == "alice"

    @pytest.mark.asyncio
    async def test_injects_thread_context_when_event_ts_in_thread_reply(self, pending_slack_module):
        """First bot reply in a thread (pending path) fetches context when event_ts is set."""
        mock_slack_client = AsyncMock()
        mock_slack_client.chat_postMessage.return_value = {"ts": "999.000"}
        mock_sync = AsyncMock()
        mock_call_agent = AsyncMock(return_value=("The answer", "sess-new", [], ""))
        mock_fetch = AsyncMock(return_value=[("U_EVE", "Eve", "prior")])

        pending_slack_module.app_config.slack_bot_token = "xoxb-test"

        _tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("slack_sdk.web.async_client.AsyncWebClient", return_value=mock_slack_client),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._fetch_thread_context", mock_fetch),
            patch("app.routes.slack._call_agent", mock_call_agent),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._resolve_oidc_username", return_value="alice"),
            patch("app.routes.slack._sync_slack_session", mock_sync),
        ):
            await pending_slack_module._answer_pending_slack_question(
                "U123",
                "sess-auth",
                "C123",
                "111.222",
                "what is GMV",
                event_ts="888.888",
            )

        mock_fetch.assert_awaited_once_with(
            mock_slack_client, "C123", "111.222", "888.888"
        )
        mock_call_agent.assert_awaited_once()
        agent_input = mock_call_agent.await_args[0][0]
        assert "[Thread context — conversation before you were mentioned:]" in agent_input
        assert "Eve: prior" in agent_input
        assert "User's question: what is GMV" in agent_input

        mock_sync.assert_called_once()
        assert mock_sync.call_args.kwargs["context_items"] == [("U_EVE", "Eve", "prior")]

    @pytest.mark.asyncio
    async def test_thinking_placeholder_failure_still_posts_response(self, pending_slack_module):
        mock_slack_client = AsyncMock()
        mock_slack_client.chat_postMessage.side_effect = [
            Exception("rate limited"),   # thinking placeholder fails
            {"ts": "888.000"},           # final postMessage succeeds
            None,                        # omniagent link postMessage
        ]

        pending_slack_module.app_config.slack_bot_token = "xoxb-test"

        _tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("slack_sdk.web.async_client.AsyncWebClient", return_value=mock_slack_client),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._call_agent", return_value=("The answer", "sess-new", [], "")),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._resolve_oidc_username", return_value="alice"),
            patch("app.routes.slack._sync_slack_session", AsyncMock()),
        ):
            await pending_slack_module._answer_pending_slack_question(
                "U123", "sess-auth", "C123", "111.222", "what is GMV"
            )

        # Falls back to postMessage when no thinking_ts; omniagent link is a third postMessage
        mock_slack_client.chat_postMessage.assert_awaited()
        assert mock_slack_client.chat_postMessage.await_count == 3

    @pytest.mark.asyncio
    async def test_agent_error_posts_error_message(self, pending_slack_module):
        mock_slack_client = AsyncMock()
        mock_slack_client.chat_postMessage.return_value = {"ts": "777.000"}

        pending_slack_module.app_config.slack_bot_token = "xoxb-test"

        _tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("slack_sdk.web.async_client.AsyncWebClient", return_value=mock_slack_client),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._call_agent", side_effect=RuntimeError("agent crashed")),
        ):
            await pending_slack_module._answer_pending_slack_question(
                "U123", "sess-auth", "C123", "111.222", "failing query"
            )

        mock_slack_client.chat_update.assert_awaited_once()
        error_text = mock_slack_client.chat_update.call_args.kwargs["text"]
        assert "wrong" in error_text.lower() or "error" in error_text.lower()

    @pytest.mark.asyncio
    async def test_chat_update_failure_falls_back_to_post_message(self, pending_slack_module):
        """If _safe_chat_update raises, chat_postMessage delivers the response without blocks."""
        mock_slack_client = AsyncMock()
        mock_slack_client.chat_postMessage.return_value = {"ts": "999.000"}

        pending_slack_module.app_config.slack_bot_token = "xoxb-test"

        _tile = [{"agent_name": "insights_generation", "display_name": "Insights Lab", "description": ""}]
        with (
            patch("slack_sdk.web.async_client.AsyncWebClient", return_value=mock_slack_client),
            patch("app.routes.slack._get_thread_session", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._get_thread_agent_type", new_callable=AsyncMock, return_value=""),
            patch("app.routes.slack._resolve_oidc_groups", new_callable=AsyncMock, return_value=[]),
            patch("app.utils.slack_tile_router.get_accessible_chat_tiles", return_value=_tile),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._call_agent", return_value=("Actual response", "sess-new", [], "")),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._resolve_oidc_username", return_value="alice"),
            patch("app.routes.slack._sync_slack_session", AsyncMock()),
            patch("app.routes.slack._safe_chat_update", side_effect=Exception("simulated chat_update failure")),
        ):
            await pending_slack_module._answer_pending_slack_question(
                "U123", "sess-auth", "C123", "111.222", "what is GMV"
            )

        # chat_postMessage called for fallback response (no blocks) and omniagent link
        post_calls = mock_slack_client.chat_postMessage.await_args_list
        fallback_calls = [c for c in post_calls if "Actual response" in (c.kwargs.get("text") or "")]
        assert len(fallback_calls) >= 1
        fallback_kwargs = fallback_calls[0].kwargs
        assert len(fallback_kwargs["text"]) <= pending_slack_module._SLACK_CHAT_UPDATE_TEXT_LIMIT
        assert "blocks" not in fallback_kwargs
