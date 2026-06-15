"""Unit tests for :meth:`ConversationService.get_session_app`."""

from unittest.mock import MagicMock, patch

from app.storage.conversation_service import ConversationService


def test_returns_none_when_row_missing():
    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = None
    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_session_app("missing-id") is None
    mock_db.close.assert_called_once()


def test_returns_stripped_app_value():
    row = MagicMock()
    row.app = "  cortana  "
    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = row
    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_session_app("sid-1") == "cortana"
    mock_db.close.assert_called_once()


def test_returns_none_when_app_blank_after_strip():
    row = MagicMock()
    row.app = "   \t  "
    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = row
    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_session_app("sid-2") is None


def test_returns_none_when_app_is_none():
    row = MagicMock()
    row.app = None
    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = row
    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_session_app("sid-3") is None


def test_query_exception_returns_none_and_closes():
    mock_db = MagicMock()
    mock_db.query.side_effect = RuntimeError("db down")
    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_session_app("sid-err") is None
    mock_db.close.assert_called_once()
