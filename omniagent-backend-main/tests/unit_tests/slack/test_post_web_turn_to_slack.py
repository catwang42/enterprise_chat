"""Unit tests for post_web_turn_to_slack (BUG 1) and
_fetch_latest_assistant_message_for_mirror (BUG 2) in app.routes.slack."""

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.unit_tests.slack.conftest import slack_test_app_config


@pytest.fixture(scope="module")
def slack_mod():
    """Load app.routes.slack with Slack/Bolt and DB mocked."""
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


# ---------------------------------------------------------------------------
# BUG 2: _fetch_latest_assistant_message_for_mirror
# ---------------------------------------------------------------------------


def _make_session_local(first_return):
    """Build a mock SessionLocal whose query chain returns *first_return*."""
    mock_query = MagicMock()
    mock_query.filter.return_value = mock_query
    mock_query.order_by.return_value = mock_query
    mock_query.first.return_value = first_return
    mock_db = MagicMock()
    mock_db.query.return_value = mock_query
    return MagicMock(return_value=mock_db)


class TestFetchLatestAssistantMessageForMirror:
    def test_returns_none_when_no_rows(self, slack_mod):
        with patch("app.storage.connection.SessionLocal", _make_session_local(None)):
            result = slack_mod._fetch_latest_assistant_message_for_mirror("sess-1")
        assert result is None

    def test_returns_none_for_tool_prefix(self, slack_mod):
        row = MagicMock()
        row.id = 1
        row.content = "[TOOL: some_tool] result here"
        row.user_id = "u1"
        with patch("app.storage.connection.SessionLocal", _make_session_local(row)):
            result = slack_mod._fetch_latest_assistant_message_for_mirror("sess-2")
        assert result is None

    def test_returns_none_for_thinking_prefix(self, slack_mod):
        row = MagicMock()
        row.id = 2
        row.content = "[THINKING] internal reasoning text"
        row.user_id = "u1"
        with patch("app.storage.connection.SessionLocal", _make_session_local(row)):
            result = slack_mod._fetch_latest_assistant_message_for_mirror("sess-3")
        assert result is None

    def test_returns_tuple_for_normal_row(self, slack_mod):
        row = MagicMock()
        row.id = 42
        row.content = "Here is my answer."
        row.user_id = "u2"
        with patch("app.storage.connection.SessionLocal", _make_session_local(row)):
            result = slack_mod._fetch_latest_assistant_message_for_mirror("sess-4")
        assert result == (42, "Here is my answer.", "u2")

    def test_thinking_block_excluded_by_query_filter(self, slack_mod):
        """When the DB query excludes thinking_block rows and returns None, function returns None."""
        # In production, the query filters CM.message_type != 'thinking_block', so if only
        # thinking-block rows exist, first() returns None — simulated here by returning None.
        with patch("app.storage.connection.SessionLocal", _make_session_local(None)):
            result = slack_mod._fetch_latest_assistant_message_for_mirror("sess-5")
        assert result is None


# ---------------------------------------------------------------------------
# BUG 1: post_web_turn_to_slack — batch retry failure must not abort the loop
# ---------------------------------------------------------------------------


def _make_adk_session_local():
    """Mock SessionLocal for the ADKSession query inside post_web_turn_to_slack."""
    session_row = MagicMock()
    session_row.metadata_json = {
        "source": "slack",
        "channel_id": "C123",
        "thread_ts": "1.0",
    }
    session_row.app = "insights_generation"
    mock_query = MagicMock()
    mock_query.filter.return_value = mock_query
    mock_query.first.return_value = session_row
    mock_db = MagicMock()
    mock_db.query.return_value = mock_query
    return MagicMock(return_value=mock_db)


class TestPostWebTurnBatchRetry:
    """BUG 1: when batch_idx=0 raises AND its retry raises, subsequent batches are still posted."""

    @pytest.mark.asyncio
    async def test_retry_failure_does_not_abort_subsequent_batches(self, slack_mod):
        batch_a = [{"type": "section", "text": {"type": "mrkdwn", "text": "Batch A"}}]
        batch_b = [{"type": "section", "text": {"type": "mrkdwn", "text": "Batch B"}}]

        post_calls: list[dict] = []

        async def mock_chat_post(**kwargs):
            post_calls.append(kwargs)
            raise Exception("Slack API error")

        mock_web_client = MagicMock()
        mock_web_client.chat_postMessage = mock_chat_post

        redis_mock = AsyncMock()
        redis_mock.set = AsyncMock(return_value=True)

        cfg = slack_test_app_config()
        cfg.slack_bot_token = "xoxb-test"
        cfg.frontend_url = ""

        with (
            patch.object(slack_mod, "app_config", cfg),
            patch("app.storage.connection.SessionLocal", _make_adk_session_local()),
            patch.object(
                slack_mod,
                "_fetch_latest_assistant_message_for_mirror",
                return_value=(1, "enc_content", "user123"),
            ),
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="Reply text"),
            patch.object(slack_mod, "_get_slack_redis", return_value=redis_mock),
            patch("slack_sdk.web.async_client.AsyncWebClient", return_value=mock_web_client),
            patch.object(slack_mod, "chunk_blocks_for_slack_messages", return_value=[batch_a, batch_b]),
            patch.object(slack_mod, "_mirror_post_fallback_text", return_value="fallback"),
            patch.object(slack_mod, "build_web_mirror_response_blocks", return_value=[]),
            patch.object(slack_mod, "md_to_slack_mrkdwn", side_effect=lambda x: x),
            patch.object(slack_mod, "truncate_for_slack", side_effect=lambda x, **kw: x),
            patch.object(slack_mod, "plain_text_preview_from_user_input", return_value="Question"),
        ):
            await slack_mod.post_web_turn_to_slack("sess-batch", "user question")

        # batch_idx=0: 1st attempt (with metadata) + retry (without metadata) = 2 calls
        # batch_idx=1: 1 attempt (without metadata) = 1 call
        # Total: 3
        assert len(post_calls) == 3, (
            f"Expected 3 chat_postMessage calls (2 for batch 0 + 1 for batch 1), got {len(post_calls)}: {post_calls}"
        )
        assert "metadata" in post_calls[0], "First call should include metadata"
        assert "metadata" not in post_calls[1], "Retry (batch 0) should not include metadata"
        assert "metadata" not in post_calls[2], "Batch 1 should not include metadata"
