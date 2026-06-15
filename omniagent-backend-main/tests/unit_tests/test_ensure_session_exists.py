"""Unit tests for ensure_session_exists with parent_session_id (ADW-10906)."""

from unittest.mock import MagicMock, patch

import pytest

from app.storage.conversation_service import ConversationService
from app.storage.models import ADKSession


@pytest.fixture
def mock_db():
    """Create a mock database session."""
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    return db


class TestEnsureSessionExistsParentSessionId:
    """Tests for parent_session_id support in ensure_session_exists."""

    def test_creates_session_with_parent_session_id(self, mock_db):
        """Sub-agent session should store parent_session_id."""
        ConversationService.ensure_session_exists(
            session_id="child-session-123",
            user_id="user_1",
            app_name="insights_generation",
            agent_type="insights_generation",
            db=mock_db,
            parent_session_id="parent-session-456",
        )

        mock_db.add.assert_called_once()
        created_session = mock_db.add.call_args[0][0]
        assert isinstance(created_session, ADKSession)
        assert created_session.session_id == "child-session-123"
        assert created_session.parent_session_id == "parent-session-456"

    def test_creates_session_without_parent_session_id(self, mock_db):
        """Top-level session should have parent_session_id as None."""
        ConversationService.ensure_session_exists(
            session_id="top-level-session-789",
            user_id="user_1",
            app_name="insights_generation",
            agent_type="insights_generation",
            db=mock_db,
        )

        mock_db.add.assert_called_once()
        created_session = mock_db.add.call_args[0][0]
        assert created_session.parent_session_id is None

    def test_creates_session_with_explicit_none_parent(self, mock_db):
        """Explicitly passing None for parent_session_id should behave like omitting it."""
        ConversationService.ensure_session_exists(
            session_id="session-abc",
            user_id="user_1",
            app_name="insights_generation",
            agent_type="insights_generation",
            db=mock_db,
            parent_session_id=None,
        )

        created_session = mock_db.add.call_args[0][0]
        assert created_session.parent_session_id is None

    def test_existing_session_does_not_overwrite_parent(self, mock_db):
        """If session already exists, it should not be recreated (parent_session_id preserved)."""
        existing_session = MagicMock(spec=ADKSession)
        existing_session.parent_session_id = "original-parent"
        mock_db.query.return_value.filter.return_value.first.return_value = existing_session

        ConversationService.ensure_session_exists(
            session_id="existing-session",
            user_id="user_1",
            app_name="insights_generation",
            agent_type="insights_generation",
            db=mock_db,
            parent_session_id="different-parent",
        )

        mock_db.add.assert_not_called()
        assert existing_session.parent_session_id == "original-parent"

    def test_refresh_listing_fields_updates_row_without_second_query(self, mock_db):
        """Opt-in refresh updates app/listing columns on the ORM instance from the first SELECT."""
        existing_session = MagicMock(spec=ADKSession)
        existing_session.parent_session_id = "keep-me"
        mock_db.query.return_value.filter.return_value.first.return_value = existing_session

        meta = {"source": "slack", "thread_ts": "1.2"}
        ConversationService.ensure_session_exists(
            session_id="existing-session",
            user_id="new_owner",
            app_name="Slack",
            agent_type="insights_generation",
            db=mock_db,
            metadata_json=meta,
            refresh_listing_fields=True,
        )

        mock_db.add.assert_not_called()
        assert existing_session.app_name == "Slack"
        assert existing_session.app == "insights_generation"
        assert existing_session.user_id == "new_owner"
        assert existing_session.metadata_json == meta
        assert existing_session.parent_session_id == "keep-me"
