"""Unit tests for _fetch_thread_context and the context injection in handle_app_mention."""

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.utils.slack_thread_context import (
    SLACK_THREAD_CONTEXT_MAX_MESSAGES,
    _slack_user_display_name,
)
from tests.unit_tests.slack.conftest import slack_test_app_config

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_fake_bolt_app(event_registry: dict, action_registry: dict) -> MagicMock:
    app = MagicMock()
    app.event = lambda name: lambda f: event_registry.__setitem__(name, f) or f
    app.action = lambda name: lambda f: action_registry.__setitem__(name, f) or f
    return app


@pytest.fixture(scope="module")
def slack_module():
    """Load app.routes.slack with mocked Slack credentials and return the module."""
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


@pytest.fixture(scope="module")
def slack_handlers():
    """Load app.routes.slack with a fake Bolt app and return handler registries."""
    event_registry: dict = {}
    action_registry: dict = {}
    fake_bolt = _make_fake_bolt_app(event_registry, action_registry)

    cached = sys.modules.pop("app.routes.slack", None)
    try:
        with (
            patch("app.core.config.app_config", slack_test_app_config()),
            patch("slack_bolt.async_app.AsyncApp", return_value=fake_bolt),
            patch("slack_bolt.adapter.fastapi.async_handler.AsyncSlackRequestHandler"),
        ):
            import app.routes.slack  # noqa: F401

            yield event_registry, action_registry
    finally:
        sys.modules.pop("app.routes.slack", None)
        if cached is not None:
            sys.modules["app.routes.slack"] = cached


def _user_info(uid: str, display_name: str) -> dict:
    return {
        "user": {"profile": {"display_name": display_name}, "real_name": display_name}
    }


# ---------------------------------------------------------------------------
# _fetch_thread_context
# ---------------------------------------------------------------------------


class TestFetchThreadContext:
    @pytest.mark.asyncio
    async def test_returns_formatted_context(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_replies.return_value = {
            "messages": [
                {
                    "ts": "100.000",
                    "user": "U001",
                    "text": "Hey, what happened to GMV yesterday?",
                },
                {
                    "ts": "100.001",
                    "user": "U002",
                    "text": "It dropped 15% due to a promo ending",
                },
                {
                    "ts": "100.002",
                    "user": "U001",
                    "text": "<@BOT> can you give me a full breakdown?",
                },
            ]
        }
        name_map = {"U001": "Alice", "U002": "Bob"}
        mock_client.users_info.side_effect = lambda user: _user_info(
            user, name_map[user]
        )

        result = await slack_module._fetch_thread_context(
            mock_client, "C123", "100.000", "100.002"
        )

        assert ("U001", "Alice", "Hey, what happened to GMV yesterday?") in result
        assert ("U002", "Bob", "It dropped 15% due to a promo ending") in result
        # Current mention message must be excluded
        assert not any("breakdown" in t for _, _, t in result)

    @pytest.mark.asyncio
    async def test_includes_bot_messages_with_bot_id_as_uid(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_replies.return_value = {
            "messages": [
                {"ts": "1.0", "user": "U001", "text": "human message"},
                {"ts": "1.1", "bot_id": "B001", "text": "bot reply", "user": "U001"},
                {"ts": "1.2", "user": "U001", "text": "<@BOT> question"},
            ]
        }
        mock_client.users_info.return_value = _user_info("U001", "Alice")

        result = await slack_module._fetch_thread_context(
            mock_client, "C123", "1.0", "1.2"
        )

        assert ("U001", "Alice", "human message") in result
        assert ("B001", "B001", "bot reply") in result

    @pytest.mark.asyncio
    async def test_filters_current_mention(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_replies.return_value = {
            "messages": [
                {"ts": "1.0", "user": "U001", "text": "background info"},
                {
                    "ts": "1.1",
                    "user": "U001",
                    "text": "<@BOT> this is the current mention",
                },
            ]
        }
        mock_client.users_info.return_value = _user_info("U001", "Alice")

        result = await slack_module._fetch_thread_context(
            mock_client, "C123", "1.0", "1.1"
        )

        assert ("U001", "Alice", "background info") in result
        assert not any("current mention" in t for _, _, t in result)

    @pytest.mark.asyncio
    async def test_returns_empty_on_api_failure(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_replies.side_effect = Exception("Slack API down")

        result = await slack_module._fetch_thread_context(
            mock_client, "C123", "1.0", "1.1"
        )

        assert result == []

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_qualifying_messages(self, slack_module):
        mock_client = AsyncMock()
        # Only the current message, no prior human messages
        mock_client.conversations_replies.return_value = {
            "messages": [
                {"ts": "1.1", "user": "U001", "text": "<@BOT> question"},
            ]
        }

        result = await slack_module._fetch_thread_context(
            mock_client, "C123", "1.0", "1.1"
        )

        assert result == []

    @pytest.mark.asyncio
    async def test_falls_back_to_user_id_on_users_info_failure(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_replies.return_value = {
            "messages": [
                {"ts": "1.0", "user": "U999", "text": "fallback test"},
                {"ts": "1.1", "user": "U999", "text": "<@BOT> question"},
            ]
        }
        mock_client.users_info.side_effect = Exception("users.info failed")

        result = await slack_module._fetch_thread_context(
            mock_client, "C123", "1.0", "1.1"
        )

        assert ("U999", "U999", "fallback test") in result

    @pytest.mark.asyncio
    async def test_filters_empty_text_messages(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_replies.return_value = {
            "messages": [
                {"ts": "1.0", "user": "U001", "text": "   "},  # whitespace only
                {"ts": "1.1", "user": "U001", "text": "real message"},
                {"ts": "1.2", "user": "U001", "text": "<@BOT> question"},
            ]
        }
        mock_client.users_info.return_value = _user_info("U001", "Alice")

        result = await slack_module._fetch_thread_context(
            mock_client, "C123", "1.0", "1.2"
        )

        assert result == [("U001", "Alice", "real message")]

    @pytest.mark.asyncio
    async def test_caps_to_last_n_messages(self, slack_module):
        mock_client = AsyncMock()
        msgs = [
            {"ts": f"100.{i:03d}", "user": "U001", "text": f"msg{i}"} for i in range(15)
        ]
        msgs.append(
            {"ts": "100.999", "user": "U001", "text": "<@BOT> question"},
        )
        mock_client.conversations_replies.return_value = {"messages": msgs}
        mock_client.users_info.return_value = _user_info("U001", "Alice")

        result = await slack_module._fetch_thread_context(
            mock_client, "C123", "100.000", "100.999"
        )

        assert len(result) == SLACK_THREAD_CONTEXT_MAX_MESSAGES
        assert result[0] == ("U001", "Alice", "msg5")
        assert result[-1] == ("U001", "Alice", "msg14")

    @pytest.mark.asyncio
    async def test_caps_single_message_by_character_budget(self, slack_module):
        long = "x" * 9000
        mock_client = AsyncMock()
        mock_client.conversations_replies.return_value = {
            "messages": [
                {"ts": "1.0", "user": "U001", "text": long},
                {"ts": "1.1", "user": "U001", "text": "<@BOT> q"},
            ]
        }
        mock_client.users_info.return_value = _user_info("U001", "Alice")

        with patch(
            "app.utils.slack_thread_context.SLACK_THREAD_CONTEXT_MAX_CHARS", 120
        ):
            result = await slack_module._fetch_thread_context(
                mock_client, "C123", "1.0", "1.1"
            )

        assert len(result) == 1
        uid, name, text = result[0]
        assert name == "Alice"
        assert len(f"{name}: {text}") <= 120
        assert text.endswith("...")

    @pytest.mark.asyncio
    async def test_drops_oldest_messages_for_char_budget(self, slack_module):
        """Several short rows: whole oldest lines removed until under budget."""
        mock_client = AsyncMock()
        rows = [{"ts": f"2.{i}", "user": "U001", "text": f"line{i}"} for i in range(8)]
        rows.append({"ts": "2.99", "user": "U001", "text": "<@BOT> q"})
        mock_client.conversations_replies.return_value = {"messages": rows}
        mock_client.users_info.return_value = _user_info("U001", "Alice")

        with patch("app.utils.slack_thread_context.SLACK_THREAD_CONTEXT_MAX_CHARS", 80):
            result = await slack_module._fetch_thread_context(
                mock_client, "C123", "2.0", "2.99"
            )

        formatted = slack_module._format_thread_context_for_agent(result)
        assert len(formatted) <= 80
        assert "line7" in formatted
        assert "line0" not in formatted

    def test_format_thread_context_for_agent(self, slack_module):
        out = slack_module._format_thread_context_for_agent(
            [("U001", "wenzhong.tan", "secret code= AAAAA"), ("U002", "Bob", "hello")]
        )
        assert out == "wenzhong.tan: secret code= AAAAA\nBob: hello"


class TestSlackUserDisplayName:
    """Fallback chain: display_name → display_name_normalized → real_name → name → uid."""

    def _user_info_response(
        self,
        *,
        display_name: str = "",
        display_name_normalized: str = "",
        real_name: str = "",
        name: str = "",
    ) -> dict:
        return {
            "user": {
                "profile": {
                    "display_name": display_name,
                    "display_name_normalized": display_name_normalized,
                },
                "real_name": real_name,
                "name": name,
            }
        }

    @pytest.mark.asyncio
    async def test_uses_display_name_when_present(self, slack_module):
        client = AsyncMock()
        client.users_info.return_value = self._user_info_response(
            display_name="Alice",
            display_name_normalized="alice",
            real_name="Alice Smith",
            name="alice.smith",
        )
        uid, name = await _slack_user_display_name(client, "U001")
        assert name == "Alice"

    @pytest.mark.asyncio
    async def test_falls_back_to_display_name_normalized(self, slack_module):
        client = AsyncMock()
        client.users_info.return_value = self._user_info_response(
            display_name="",
            display_name_normalized="alice",
            real_name="Alice Smith",
            name="alice.smith",
        )
        uid, name = await _slack_user_display_name(client, "U001")
        assert name == "alice"

    @pytest.mark.asyncio
    async def test_falls_back_to_real_name(self, slack_module):
        client = AsyncMock()
        client.users_info.return_value = self._user_info_response(
            display_name="",
            display_name_normalized="",
            real_name="Alice Smith",
            name="alice.smith",
        )
        uid, name = await _slack_user_display_name(client, "U001")
        assert name == "Alice Smith"

    @pytest.mark.asyncio
    async def test_falls_back_to_name(self, slack_module):
        client = AsyncMock()
        client.users_info.return_value = self._user_info_response(
            display_name="",
            display_name_normalized="",
            real_name="",
            name="alice.smith",
        )
        uid, name = await _slack_user_display_name(client, "U001")
        assert name == "alice.smith"

    @pytest.mark.asyncio
    async def test_falls_back_to_uid_when_all_empty(self, slack_module):
        client = AsyncMock()
        client.users_info.return_value = self._user_info_response()
        uid, name = await _slack_user_display_name(client, "U001")
        assert name == "U001"

    @pytest.mark.asyncio
    async def test_falls_back_to_uid_on_api_error(self, slack_module):
        client = AsyncMock()
        client.users_info.side_effect = Exception("Slack API down")
        uid, name = await _slack_user_display_name(client, "U999")
        assert uid == "U999"
        assert name == "U999"


class TestShouldInjectSlackThreadPreamble:
    def test_inject_when_first_reply_in_thread(self, slack_module):
        assert slack_module._should_inject_slack_thread_preamble(
            "200.000", "200.001", ""
        )

    def test_skip_top_level_mention(self, slack_module):
        assert not slack_module._should_inject_slack_thread_preamble(
            "300.000", "300.000", ""
        )

    def test_skip_when_redis_session_exists(self, slack_module):
        assert not slack_module._should_inject_slack_thread_preamble(
            "200.000", "200.001", "sess-1"
        )

    def test_skip_when_redis_error(self, slack_module):
        assert not slack_module._should_inject_slack_thread_preamble(
            "200.000", "200.001", None
        )

    def test_skip_empty_trigger_ts(self, slack_module):
        assert not slack_module._should_inject_slack_thread_preamble("200.000", "", "")


# ---------------------------------------------------------------------------
# handle_app_mention — context injection
# ---------------------------------------------------------------------------


def _thread_event(
    text: str = "<@BOT> my question", ts: str = "200.001", thread_ts: str = "200.000"
) -> dict:
    return {
        "ts": ts,
        "thread_ts": thread_ts,
        "channel": "C123",
        "text": text,
        "user": "U999",
    }


def _toplevel_event(text: str = "<@BOT> my question", ts: str = "300.000") -> dict:
    """Event with no thread_ts — a top-level channel message."""
    return {"ts": ts, "channel": "C123", "text": text, "user": "U999"}


class TestHandleAppMentionContextInjection:
    @pytest.mark.asyncio
    async def test_first_mention_in_thread_prepends_context(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _thread_event()

        captured_inputs = []

        async def _capture_agent(user_input, *args, **kwargs):
            captured_inputs.append(user_input)
            return ("answer", "sess-new", [], "")

        mock_sync = AsyncMock()
        _tile = [
            {
                "agent_name": "insights_generation",
                "display_name": "Insights Lab",
                "description": "",
            }
        ]
        with (
            patch(
                "app.routes.slack.get_oidc_session_for_slack_user",
                return_value="sess-auth",
            ),
            patch(
                "app.routes.slack._get_thread_session",
                new_callable=AsyncMock,
                return_value="",
            ),
            patch(
                "app.routes.slack._get_thread_agent_type",
                new_callable=AsyncMock,
                return_value="",
            ),
            patch(
                "app.routes.slack._resolve_oidc_groups",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=_tile,
            ),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch(
                "app.routes.slack._fetch_thread_context",
                new_callable=AsyncMock,
                return_value=[("U001", "Alice", "prior context message")],
            ),
            patch("app.routes.slack._call_agent", side_effect=_capture_agent),
            patch("app.routes.slack._sync_slack_session", mock_sync),
            patch("app.routes.slack._resolve_oidc_username", return_value="alice"),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        assert len(captured_inputs) == 1
        injected = captured_inputs[0]
        assert "Thread context" in injected
        assert "Alice: prior context message" in injected
        assert "User's question: my question" in injected

    @pytest.mark.asyncio
    async def test_existing_session_skips_fetch(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _thread_event()

        mock_fetch = AsyncMock(return_value=[])
        mock_sync = AsyncMock()
        _tile = [
            {
                "agent_name": "insights_generation",
                "display_name": "Insights Lab",
                "description": "",
            }
        ]
        with (
            patch(
                "app.routes.slack.get_oidc_session_for_slack_user",
                return_value="sess-auth",
            ),
            patch(
                "app.routes.slack._get_thread_session",
                new_callable=AsyncMock,
                return_value="existing-session",
            ),
            patch(
                "app.routes.slack._get_thread_agent_type",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch(
                "app.routes.slack._resolve_oidc_groups",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=_tile,
            ),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", mock_fetch),
            patch(
                "app.routes.slack._call_agent",
                return_value=("answer", "sess-new", [], ""),
            ),
            patch("app.routes.slack._sync_slack_session", mock_sync),
            patch("app.routes.slack._resolve_oidc_username", return_value="alice"),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_fetch.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_top_level_mention_skips_fetch(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _toplevel_event()

        mock_fetch = AsyncMock(return_value=[])
        mock_sync = AsyncMock()
        _tile = [
            {
                "agent_name": "insights_generation",
                "display_name": "Insights Lab",
                "description": "",
            }
        ]
        with (
            patch(
                "app.routes.slack.get_oidc_session_for_slack_user",
                return_value="sess-auth",
            ),
            patch(
                "app.routes.slack._get_thread_session",
                new_callable=AsyncMock,
                return_value="",
            ),
            patch(
                "app.routes.slack._get_thread_agent_type",
                new_callable=AsyncMock,
                return_value="",
            ),
            patch(
                "app.routes.slack._resolve_oidc_groups",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=_tile,
            ),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch("app.routes.slack._fetch_thread_context", mock_fetch),
            patch(
                "app.routes.slack._call_agent",
                return_value=("answer", "sess-new", [], ""),
            ),
            patch("app.routes.slack._sync_slack_session", mock_sync),
            patch("app.routes.slack._resolve_oidc_username", return_value="alice"),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        mock_fetch.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_qualifying_messages_passes_input_unchanged(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["app_mention"]

        mock_client = AsyncMock()
        mock_client.chat_postMessage.return_value = {"ts": "999.000"}
        event = _thread_event(text="<@BOT> what is the trend")

        captured_inputs = []

        async def _capture_agent(user_input, *args, **kwargs):
            captured_inputs.append(user_input)
            return ("answer", "sess-new", [], "")

        mock_sync = AsyncMock()
        _tile = [
            {
                "agent_name": "insights_generation",
                "display_name": "Insights Lab",
                "description": "",
            }
        ]
        with (
            patch(
                "app.routes.slack.get_oidc_session_for_slack_user",
                return_value="sess-auth",
            ),
            patch(
                "app.routes.slack._get_thread_session",
                new_callable=AsyncMock,
                return_value="",
            ),
            patch(
                "app.routes.slack._get_thread_agent_type",
                new_callable=AsyncMock,
                return_value="",
            ),
            patch(
                "app.routes.slack._resolve_oidc_groups",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=_tile,
            ),
            patch(
                "app.utils.slack_tile_router.classify_message_to_tile",
                new_callable=AsyncMock,
                return_value="insights_generation",
            ),
            patch("app.routes.slack._set_thread_agent_type", new_callable=AsyncMock),
            patch("app.routes.slack._set_thread_session", new_callable=AsyncMock),
            patch(
                "app.routes.slack._fetch_thread_context",
                new_callable=AsyncMock,
                return_value=[],
            ),  # no context
            patch("app.routes.slack._call_agent", side_effect=_capture_agent),
            patch("app.routes.slack._sync_slack_session", mock_sync),
            patch("app.routes.slack._resolve_oidc_username", return_value="alice"),
        ):
            await handler(event=event, client=mock_client, say=AsyncMock())

        assert captured_inputs[0] == "what is the trend"


# ---------------------------------------------------------------------------
# handle_message — non-bot thread reply sync
# ---------------------------------------------------------------------------


def _thread_reply_event(
    text: str = "What about XYZ123",
    user: str = "U999",
    thread_ts: str = "111.000",
    ts: str = "111.999",
    **kwargs,
) -> dict:
    return {
        "ts": ts,
        "thread_ts": thread_ts,
        "channel": "C123",
        "text": text,
        "user": user,
        **kwargs,
    }


class TestHandleMessage:
    @pytest.fixture(autouse=True)
    def _stub_owner_cache_io(self):
        with (
            patch(
                "app.routes.slack._get_cached_session_owner",
                AsyncMock(return_value=None),
            ),
            patch("app.routes.slack._set_cached_session_owner", new_callable=AsyncMock),
        ):
            yield

    @pytest.mark.asyncio
    async def test_handle_message_stores_thread_reply(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        mock_db = MagicMock()
        mock_session_row = MagicMock()
        mock_session_row.user_id = "alice"
        mock_db.query.return_value.filter_by.return_value.first.return_value = (
            mock_session_row
        )

        with (
            patch("app.routes.slack._get_thread_session", return_value="sess-abc"),
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch("app.routes.slack.ConversationService") as mock_svc,
        ):
            await handler(event=_thread_reply_event(), client=AsyncMock())

        mock_svc.add_message.assert_called_once()
        call_kwargs = mock_svc.add_message.call_args.kwargs
        assert call_kwargs["session_id"] == "sess-abc"
        assert call_kwargs["role"] == "user"
        assert call_kwargs["content"] == "What about XYZ123"
        assert call_kwargs["user_id"] == "alice"
        assert call_kwargs["metadata_json"]["event_type"] == "slack_thread_reply"

    @pytest.mark.asyncio
    async def test_handle_message_skips_no_session(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        with (
            patch("app.routes.slack._get_thread_session", return_value=""),
            patch("app.routes.slack.ConversationService") as mock_svc,
        ):
            await handler(event=_thread_reply_event(), client=AsyncMock())

        mock_svc.add_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_message_skips_bot_message_via_bot_id(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        with patch("app.routes.slack.ConversationService") as mock_svc:
            await handler(
                event=_thread_reply_event(bot_id="B001"),
                client=AsyncMock(),
            )

        mock_svc.add_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_message_skips_subtype_bot_message(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        with patch("app.routes.slack.ConversationService") as mock_svc:
            await handler(
                event=_thread_reply_event(subtype="bot_message"),
                client=AsyncMock(),
            )

        mock_svc.add_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_message_skips_message_changed(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        with patch("app.routes.slack.ConversationService") as mock_svc:
            await handler(
                event=_thread_reply_event(subtype="message_changed"),
                client=AsyncMock(),
            )

        mock_svc.add_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_message_skips_top_level(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        # No thread_ts → top-level channel message
        event = {"ts": "111.000", "channel": "C123", "text": "hello", "user": "U999"}
        with patch("app.routes.slack.ConversationService") as mock_svc:
            await handler(event=event, client=AsyncMock())

        mock_svc.add_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_message_skips_ts_equals_thread_ts(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        # thread_ts == ts → parent message, not a reply
        event = _thread_reply_event(ts="111.000", thread_ts="111.000")
        with patch("app.routes.slack.ConversationService") as mock_svc:
            await handler(event=event, client=AsyncMock())

        mock_svc.add_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_message_skips_mention(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        with (
            patch("app.routes.slack._get_thread_session", return_value="sess-abc"),
            patch("app.routes.slack.ConversationService") as mock_svc,
        ):
            await handler(
                event=_thread_reply_event(text="<@U001> follow-up question"),
                client=AsyncMock(),
            )

        mock_svc.add_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_message_uses_session_owner_user_id(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        mock_db = MagicMock()
        mock_session_row = MagicMock()
        mock_session_row.user_id = "owner@example.com"
        mock_db.query.return_value.filter_by.return_value.first.return_value = (
            mock_session_row
        )

        with (
            patch("app.routes.slack._get_thread_session", return_value="sess-xyz"),
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch("app.routes.slack.ConversationService") as mock_svc,
        ):
            await handler(event=_thread_reply_event(user="U777"), client=AsyncMock())

        call_kwargs = mock_svc.add_message.call_args.kwargs
        assert call_kwargs["user_id"] == "owner@example.com"

    @pytest.mark.asyncio
    async def test_handle_message_uses_redis_cached_owner_skips_db(
        self, slack_handlers
    ):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]
        mock_session_local = MagicMock()

        with (
            patch("app.routes.slack._get_thread_session", return_value="sess-xyz"),
            patch(
                "app.routes.slack._get_cached_session_owner",
                AsyncMock(return_value="owner@example.com"),
            ),
            patch("app.routes.slack.SessionLocal", mock_session_local),
            patch("app.routes.slack.ConversationService") as mock_svc,
        ):
            await handler(event=_thread_reply_event(user="U777"), client=AsyncMock())

        mock_session_local.assert_not_called()
        call_kwargs = mock_svc.add_message.call_args.kwargs
        assert call_kwargs["user_id"] == "owner@example.com"

    @pytest.mark.asyncio
    async def test_handle_message_fallback_user_id(self, slack_handlers):
        event_registry, _ = slack_handlers
        handler = event_registry["message"]

        mock_db = MagicMock()
        mock_db.query.return_value.filter_by.return_value.first.return_value = None

        with (
            patch("app.routes.slack._get_thread_session", return_value="sess-xyz"),
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch("app.routes.slack.ConversationService") as mock_svc,
        ):
            await handler(event=_thread_reply_event(user="U888"), client=AsyncMock())

        call_kwargs = mock_svc.add_message.call_args.kwargs
        assert call_kwargs["user_id"] == "U888"
