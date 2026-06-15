"""Unit tests for conversation history API (message_type, sender, is_invoker)."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.server import app
from app.storage.connection import get_session
from app.storage.conversation_service import (
    ConversationMessage as SvcConversationMessage,
)
from app.storage.models import ADKSession


class TestConversationMessagePydantic:
    """ConversationMessage response model exposes Slack thread fields."""

    def test_optional_slack_fields_present(self):
        from app.routes.conversation import ConversationMessage

        assert "message_type" in ConversationMessage.model_fields
        assert "sender" in ConversationMessage.model_fields
        assert "is_invoker" in ConversationMessage.model_fields

    def test_defaults_none(self):
        from app.routes.conversation import ConversationMessage

        m = ConversationMessage(
            role="user",
            content="hi",
            timestamp=1704110400.0,
            formatted_time="2024-01-01 12:00:00",
        )
        assert m.message_type is None
        assert m.sender is None
        assert m.is_invoker is None


class TestGetConversationHistory:
    @pytest.fixture
    def mock_db(self):
        return MagicMock()

    @pytest.fixture
    def client(self, mock_db):
        adk_session = MagicMock()
        adk_session.summarization_count = 0

        def query_side_effect(model):
            q = MagicMock()
            q.filter.return_value = q
            q.first.return_value = adk_session if model is ADKSession else None
            return q

        mock_db.query.side_effect = query_side_effect

        app.dependency_overrides[get_session] = lambda: mock_db
        yield TestClient(app)
        app.dependency_overrides.pop(get_session, None)

    @staticmethod
    def _sample_messages():
        ts = 1704110400.0
        return [
            SvcConversationMessage(
                "user",
                "hello",
                ts,
                token_count=3,
                message_type=None,
                metadata_json=None,
                user_id=None,
            ),
            SvcConversationMessage(
                "assistant",
                "reply",
                ts + 1,
                token_count=5,
                message_type=None,
                metadata_json=None,
                user_id=None,
            ),
            SvcConversationMessage(
                "user",
                "thread line",
                ts + 2,
                token_count=2,
                message_type="slack_thread_context",
                metadata_json={"is_invoker": False},
                user_id="alice",
            ),
            SvcConversationMessage(
                "user",
                "invoker line",
                ts + 3,
                token_count=2,
                message_type="slack_thread_context",
                metadata_json={"is_invoker": True},
                user_id="bob",
            ),
        ]

    @patch("app.routes.conversation._get_session_context_tokens", new_callable=AsyncMock)
    @patch("app.routes.conversation.ConversationService.get_conversation_messages")
    def test_history_populates_slack_fields(
        self, mock_get_messages, mock_context_tokens, client, mock_db
    ):
        mock_get_messages.return_value = self._sample_messages()
        mock_context_tokens.return_value = 0

        r = client.get("/api/conversations/history/slack-session-1")
        assert r.status_code == status.HTTP_200_OK
        data = r.json()
        msgs = data["messages"]
        assert len(msgs) == 4

        assert msgs[0]["message_type"] is None
        assert msgs[0]["sender"] is None
        assert msgs[0]["is_invoker"] is None

        assert msgs[1]["message_type"] is None
        assert msgs[1]["sender"] is None
        assert msgs[1]["is_invoker"] is None

        assert msgs[2]["message_type"] == "slack_thread_context"
        assert msgs[2]["sender"] == "alice"
        assert msgs[2]["is_invoker"] is False

        assert msgs[3]["message_type"] == "slack_thread_context"
        assert msgs[3]["sender"] == "bob"
        assert msgs[3]["is_invoker"] is True


class TestGetSharedConversation:
    @pytest.fixture
    def mock_db(self):
        return MagicMock()

    @pytest.fixture
    def client_shared(self, mock_db):
        from app.routes.system_prompts import get_current_user_info

        adk_session = MagicMock(spec=ADKSession)
        adk_session.app = "test_agent"
        adk_session.app_name = "Test Agent"

        def query_side_effect(model):
            q = MagicMock()
            q.filter.return_value = q
            q.first.return_value = adk_session if model is ADKSession else None
            return q

        mock_db.query.side_effect = query_side_effect

        app.dependency_overrides[get_session] = lambda: mock_db
        app.dependency_overrides[get_current_user_info] = lambda: ("viewer", ["some-group"])
        yield TestClient(app)
        app.dependency_overrides.pop(get_session, None)
        app.dependency_overrides.pop(get_current_user_info, None)

    @patch("app.storage.share_view_events_repository.ShareViewEventsRepository")
    @patch("app.routes.conversation._validate_tile_access_permissions")
    @patch("app.routes.conversation.ConversationShareRepository")
    @patch("app.routes.conversation.ConversationService.get_conversation_messages")
    def test_shared_populates_slack_fields(
        self,
        mock_get_messages,
        mock_share_repo_cls,
        mock_validate,
        mock_view_repo_cls,
        client_shared,
    ):
        ts = 1704110400.0
        mock_get_messages.return_value = [
            SvcConversationMessage(
                "user",
                "hello",
                ts,
                token_count=3,
                message_type=None,
                metadata_json=None,
                user_id=None,
            ),
            SvcConversationMessage(
                "user",
                "ctx",
                ts + 1,
                token_count=1,
                message_type="slack_thread_context",
                metadata_json={"is_invoker": False},
                user_id="alice",
            ),
        ]

        share = MagicMock()
        share.session_id = "sess-shared"
        share.is_expired.return_value = False
        share.conversation_title = "Title"
        share.shared_by_user_id = "owner"
        share.share_description = None
        share.created_at = datetime(2024, 1, 1, 12, 0, 0)
        share.access_count = 1

        mock_repo = MagicMock()
        mock_repo.get_conversation_share_by_token.return_value = share
        mock_repo.get_viewer_summary.return_value = "Not yet viewed"
        mock_share_repo_cls.return_value = mock_repo

        mock_view = MagicMock()
        mock_view.get_unique_viewer_count.return_value = 0
        mock_view.get_recent_viewers.return_value = []
        mock_view_repo_cls.return_value = mock_view

        r = client_shared.get("/api/conversations/shared/test-token-uuid")
        assert r.status_code == status.HTTP_200_OK
        body = r.json()
        msgs = body["messages"]
        assert len(msgs) == 2
        assert msgs[0]["message_type"] is None
        assert msgs[0]["sender"] is None
        assert msgs[0]["is_invoker"] is None
        assert msgs[1]["message_type"] == "slack_thread_context"
        assert msgs[1]["sender"] == "alice"
        assert msgs[1]["is_invoker"] is False
        mock_validate.assert_called()
