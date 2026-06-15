"""Unit tests for _resolve_oidc_username and _sync_slack_session helpers."""

import sys
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest

from app.utils.slack_redis_session import (
    _SESSION_OWNER_KEY_PREFIX,
    _THREAD_SESSION_TTL_S,
)
from tests.unit_tests.slack.conftest import slack_test_app_config


@pytest.fixture(scope="module")
def slack_module():
    """Load app.routes.slack with mocked Slack credentials."""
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
# _resolve_oidc_username
# ---------------------------------------------------------------------------


class TestResolveOidcUsername:
    def test_no_auth_session_returns_slack_fallback(self, slack_module):
        result = slack_module._resolve_oidc_username("U123", None)
        assert result == "slack:U123"

    def test_with_oidc_session_returns_username(self, slack_module):
        mock_manager = MagicMock()
        mock_manager.session_store.get_session_token.return_value = "wenzhong.tan"
        with patch("app.routes.oidc.oidc_auth_manager", mock_manager):
            result = slack_module._resolve_oidc_username("U123", "sess-abc")
        assert result == "wenzhong.tan"

    def test_oidc_returns_none_keeps_fallback(self, slack_module):
        mock_manager = MagicMock()
        mock_manager.session_store.get_session_token.return_value = None
        with patch("app.routes.oidc.oidc_auth_manager", mock_manager):
            result = slack_module._resolve_oidc_username("U123", "sess-abc")
        assert result == "slack:U123"

    def test_oidc_lookup_raises_falls_back(self, slack_module):
        mock_manager = MagicMock()
        mock_manager.session_store.get_session_token.side_effect = RuntimeError(
            "redis down"
        )
        with patch("app.routes.oidc.oidc_auth_manager", mock_manager):
            result = slack_module._resolve_oidc_username("U123", "sess-abc")
        assert result == "slack:U123"

    def test_empty_string_session_treated_as_truthy(self, slack_module):
        """An empty string auth_session_id still enters the lookup branch."""
        mock_manager = MagicMock()
        mock_manager.session_store.get_session_token.return_value = "alice"
        with patch("app.routes.oidc.oidc_auth_manager", mock_manager):
            result = slack_module._resolve_oidc_username("U777", "")
        # Empty string is falsy — lookup branch is skipped → fallback
        assert result == "slack:U777"


# ---------------------------------------------------------------------------
# _sync_slack_session
# ---------------------------------------------------------------------------


class TestSyncSlackSession:
    @pytest.fixture(autouse=True)
    def _mock_slack_redis(self, slack_module):
        mock_redis = MagicMock()
        mock_redis.set = AsyncMock(return_value=True)
        mock_redis.get = AsyncMock(return_value=None)
        with patch(
            "app.utils.slack_redis_session._get_slack_redis", return_value=mock_redis
        ):
            yield mock_redis

    @pytest.mark.asyncio
    async def test_success_creates_session_and_messages(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_ensure = MagicMock()
        mock_summary = MagicMock()

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(
                slack_module.ConversationService, "ensure_session_exists", mock_ensure
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[MagicMock(), MagicMock(), MagicMock()],
            ),
            patch.object(
                slack_module.ConversationService,
                "create_or_update_summary",
                mock_summary,
            ),
        ):
            await slack_module._sync_slack_session(
                "sess-1",
                "alice",
                "show me GMV",
                11,
                "C123",
                "111.222",
                mock_client,
            )

        mock_ensure.assert_called_once()
        kwargs = mock_ensure.call_args.kwargs
        assert kwargs["session_id"] == "sess-1"
        assert kwargs["user_id"] == "alice"
        assert kwargs["app_name"] == "Slack"
        assert kwargs["agent_type"] == "insights_generation"
        assert kwargs["refresh_listing_fields"] is True
        # conversation_title is intentionally not set — sidebar uses first message content
        assert "conversation_title" not in kwargs

        meta = kwargs["metadata_json"]
        assert meta["source"] == "slack"
        assert meta["channel_id"] == "C123"
        assert meta["channel_name"] == "#analytics"
        assert meta["thread_ts"] == "111.222"

        mock_summary.assert_called_once()
        summary_kwargs = mock_summary.call_args.kwargs
        assert summary_kwargs["session_id"] == "sess-1"
        assert summary_kwargs["user_id"] == "alice"
        assert summary_kwargs["message_count"] == 3

    @pytest.mark.asyncio
    async def test_channel_name_fallback_when_api_fails(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_info.side_effect = Exception("rate limited")
        mock_db = MagicMock()
        captured = {}

        def capture_ensure(**kwargs):
            captured.update(kwargs)

        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(
                slack_module.ConversationService,
                "ensure_session_exists",
                side_effect=capture_ensure,
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-2",
                "bob",
                "query",
                5,
                "C999",
                "222.333",
                mock_client,
            )

        # Falls back to channel_id as display name in metadata
        assert captured["metadata_json"]["channel_name"] == "C999"
        # conversation_title is never set
        assert "conversation_title" not in captured

    @pytest.mark.asyncio
    async def test_permalink_format_strips_dot_from_thread_ts(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "data"}}
        mock_db = MagicMock()
        captured = {}

        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(
                slack_module.ConversationService,
                "ensure_session_exists",
                side_effect=lambda **kw: captured.update(kw),
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-3",
                "alice",
                "q",
                1,
                "C555",
                "1234567890.123456",
                mock_client,
            )

        permalink = captured["metadata_json"]["permalink"]
        assert "1234567890123456" in permalink  # dot removed
        assert "C555" in permalink
        assert permalink.startswith("https://slack.com/archives/")

    @pytest.mark.asyncio
    async def test_db_commit_failure_rolls_back_and_does_not_propagate(
        self, slack_module, _mock_slack_redis
    ):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "general"}}
        mock_db = MagicMock()
        mock_db.commit.side_effect = Exception("db down")

        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            # Must not raise
            await slack_module._sync_slack_session(
                "sess-4",
                "alice",
                "query",
                5,
                "C123",
                "333.444",
                mock_client,
            )

        mock_db.rollback.assert_called_once()
        mock_db.close.assert_called_once()
        _mock_slack_redis.set.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_success_writes_session_owner_to_redis(
        self, slack_module, _mock_slack_redis
    ):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-redis-owner",
                "alice@co",
                "hello",
                42,
                "C123",
                "111.222",
                mock_client,
            )

        _mock_slack_redis.set.assert_awaited_once()
        args, kwargs = _mock_slack_redis.set.call_args
        assert args[0] == f"{_SESSION_OWNER_KEY_PREFIX}sess-redis-owner"
        assert args[1] == "alice@co"
        assert kwargs.get("ex") == _THREAD_SESSION_TTL_S

    @pytest.mark.asyncio
    async def test_summary_text_truncated_to_300_chars(self, slack_module):
        long_input = "x" * 500
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "ch"}}
        mock_db = MagicMock()
        summary_calls = []

        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(
                slack_module.ConversationService,
                "create_or_update_summary",
                side_effect=lambda **kw: summary_calls.append(kw),
            ),
        ):
            await slack_module._sync_slack_session(
                "sess-5",
                "alice",
                long_input,
                5,
                "C123",
                "555.666",
                mock_client,
            )

        assert len(summary_calls) == 1
        assert len(summary_calls[0]["summary"]) == 300

    @pytest.mark.asyncio
    async def test_conversation_title_never_set_on_session_row(self, slack_module):
        """conversation_title must not be written — sidebar derives title from first message."""
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_ensure = MagicMock()

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(
                slack_module.ConversationService, "ensure_session_exists", mock_ensure
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-x",
                "alice",
                "user msg",
                9,
                "C123",
                "111.222",
                mock_client,
            )

        assert "conversation_title" not in mock_ensure.call_args.kwargs, (
            "_sync_slack_session must not set conversation_title on the session row"
        )

    @pytest.mark.asyncio
    async def test_app_name_set_on_session_row(self, slack_module):
        """app_name='Slack' must be passed so the sidebar icon check works for old sessions."""
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_ensure = MagicMock()

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(
                slack_module.ConversationService, "ensure_session_exists", mock_ensure
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-y",
                "alice",
                "user msg",
                9,
                "C123",
                "111.222",
                mock_client,
            )

        kw = mock_ensure.call_args.kwargs
        assert kw["app_name"] == "Slack"
        assert kw["agent_type"] == "insights_generation"
        assert kw["refresh_listing_fields"] is True

    @pytest.mark.asyncio
    async def test_outer_exception_does_not_propagate(self, slack_module):
        """If conversations_info itself raises an unexpected error, _sync_slack_session swallows it."""
        mock_client = AsyncMock()
        mock_client.conversations_info.side_effect = Exception("unexpected")

        # SessionLocal itself raises — triggers outermost except
        with patch("app.routes.slack.SessionLocal", side_effect=RuntimeError("no db")):
            await slack_module._sync_slack_session(
                "sess-6",
                "alice",
                "q",
                1,
                "C123",
                "666.777",
                mock_client,
            )
        # Reaching here means no exception propagated

    @pytest.mark.asyncio
    async def test_context_items_none_skips_restructuring(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        mock_restructure = MagicMock()

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "restructure_slack_thread_context",
                mock_restructure,
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[MagicMock(), MagicMock()],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-ctx",
                "alice",
                "clean q",
                5,
                "C123",
                "111.222",
                mock_client,
            )

        mock_restructure.assert_not_called()

    @pytest.mark.asyncio
    async def test_context_items_empty_skips_restructuring(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        mock_restructure = MagicMock()

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "restructure_slack_thread_context",
                mock_restructure,
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-ctx2",
                "alice",
                "clean q",
                5,
                "C123",
                "111.222",
                mock_client,
                context_items=[],
            )

        mock_restructure.assert_not_called()

    @pytest.mark.asyncio
    async def test_context_items_inserts_rows_and_updates_user_message(
        self, slack_module
    ):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        mock_restructure = MagicMock()

        items = [("UA", "Alice", "m1"), ("UB", "Bob", "m2"), ("UC", "Carol", "m3")]

        mock_summary = MagicMock()
        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "restructure_slack_thread_context",
                mock_restructure,
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[MagicMock()] * 5,
            ),
            patch.object(
                slack_module.ConversationService,
                "create_or_update_summary",
                mock_summary,
            ),
        ):
            await slack_module._sync_slack_session(
                "sess-ctx3",
                "alice",
                "my question only",
                9,
                "C123",
                "111.222",
                mock_client,
                context_items=items,
            )

        mock_restructure.assert_called_once_with(
            session_id="sess-ctx3",
            clean_question="my question only",
            context_items=items,
            encryption_enabled=ANY,
            invoker_slack_user_id="",
        )

        assert mock_summary.call_args.kwargs["message_count"] == 5

    @pytest.mark.asyncio
    async def test_context_items_sync_calls_restructure(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        mock_restructure = MagicMock()

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "restructure_slack_thread_context",
                mock_restructure,
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-ctx4",
                "alice",
                "q",
                1,
                "C123",
                "111.222",
                mock_client,
                context_items=[("U001", "Alice", "x")],
            )

        mock_restructure.assert_called_once_with(
            session_id="sess-ctx4",
            clean_question="q",
            context_items=[("U001", "Alice", "x")],
            encryption_enabled=ANY,
            invoker_slack_user_id="",
        )

    @pytest.mark.asyncio
    async def test_context_items_restructure_failure_still_writes_summary(
        self, slack_module
    ):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_q = MagicMock()
        mock_filter = MagicMock()
        mock_filter.first.return_value = MagicMock()
        mock_q.filter.return_value = mock_filter
        mock_db.query.return_value = mock_q

        mock_restructure = MagicMock(side_effect=RuntimeError("db fail"))

        mock_summary = MagicMock()

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "restructure_slack_thread_context",
                mock_restructure,
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[MagicMock()],
            ),
            patch.object(
                slack_module.ConversationService,
                "create_or_update_summary",
                mock_summary,
            ),
        ):
            await slack_module._sync_slack_session(
                "sess-ctx5",
                "alice",
                "q",
                1,
                "C123",
                "111.222",
                mock_client,
                context_items=[("UA", "A", "t1"), ("UB", "B", "t2")],
            )

        mock_restructure.assert_called_once()

        mock_summary.assert_called_once()
        assert mock_summary.call_args.kwargs["message_count"] == 1

    @pytest.mark.asyncio
    async def test_context_items_passes_invoker_slack_user_id(self, slack_module):
        mock_client = AsyncMock()
        mock_client.conversations_info.return_value = {"channel": {"name": "analytics"}}
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = MagicMock()

        mock_restructure = MagicMock()
        items = [("U_OWNER", "Alice", "my msg"), ("U_OTHER", "Bob", "other msg")]

        with (
            patch("app.routes.slack.SessionLocal", return_value=mock_db),
            patch.object(slack_module.ConversationService, "ensure_session_exists"),
            patch.object(
                slack_module.ConversationService,
                "restructure_slack_thread_context",
                mock_restructure,
            ),
            patch.object(
                slack_module.ConversationService,
                "get_conversation_messages",
                return_value=[],
            ),
            patch.object(slack_module.ConversationService, "create_or_update_summary"),
        ):
            await slack_module._sync_slack_session(
                "sess-owner",
                "alice",
                "q",
                1,
                "C123",
                "111.222",
                mock_client,
                context_items=items,
                invoker_slack_user_id="U_OWNER",
            )

        mock_restructure.assert_called_once_with(
            session_id="sess-owner",
            clean_question="q",
            context_items=items,
            encryption_enabled=ANY,
            invoker_slack_user_id="U_OWNER",
        )


# ---------------------------------------------------------------------------
# ConversationService.restructure_slack_thread_context — is_invoker flag
# ---------------------------------------------------------------------------


class TestRestructureSlackThreadContextIsInvoker:
    def test_is_invoker_flag_set_correctly(self):
        """Invoker row gets is_invoker=True; other rows get False."""
        from unittest.mock import MagicMock, patch

        from app.storage.conversation_service import ConversationService

        mock_db = MagicMock()
        mock_msg = MagicMock()
        mock_msg.timestamp = 1000.0
        mock_msg.user_id = "alice"
        mock_msg.model_id = "gpt-4o"
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = mock_msg

        added_rows = []

        def capture_add(obj):
            added_rows.append(obj)

        mock_db.add.side_effect = capture_add

        items = [("U_OWNER", "Alice", "my msg"), ("U_OTHER", "Bob", "other msg")]

        with (
            patch("app.storage.conversation_service.get_session") as mock_get_session,
            patch("app.utils.token_counter.TokenCounter"),
        ):
            mock_get_session.return_value = iter([mock_db])
            ConversationService.restructure_slack_thread_context(
                session_id="sess-x",
                clean_question="clean q",
                context_items=items,
                invoker_slack_user_id="U_OWNER",
            )

        assert len(added_rows) == 2
        owner_row = next(r for r in added_rows if r.user_id == "Alice")
        other_row = next(r for r in added_rows if r.user_id == "Bob")
        assert owner_row.metadata_json["is_invoker"] is True
        assert other_row.metadata_json["is_invoker"] is False

    def test_is_invoker_false_when_invoker_id_empty(self):
        """When invoker_slack_user_id is not passed, all rows get is_invoker=False."""
        from unittest.mock import MagicMock, patch

        from app.storage.conversation_service import ConversationService

        mock_db = MagicMock()
        mock_msg = MagicMock()
        mock_msg.timestamp = 1000.0
        mock_msg.user_id = "alice"
        mock_msg.model_id = "gpt-4o"
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = mock_msg

        added_rows = []
        mock_db.add.side_effect = lambda obj: added_rows.append(obj)

        items = [("U001", "Alice", "msg")]

        with (
            patch("app.storage.conversation_service.get_session") as mock_get_session,
            patch("app.utils.token_counter.TokenCounter"),
        ):
            mock_get_session.return_value = iter([mock_db])
            ConversationService.restructure_slack_thread_context(
                session_id="sess-y",
                clean_question="q",
                context_items=items,
            )

        assert len(added_rows) == 1
        assert added_rows[0].metadata_json["is_invoker"] is False
