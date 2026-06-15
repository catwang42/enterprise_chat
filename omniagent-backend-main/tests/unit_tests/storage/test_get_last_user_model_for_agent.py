"""Unit tests for :meth:`ConversationService.get_last_user_model_for_agent`."""

from unittest.mock import MagicMock, patch

from app.storage.conversation_service import ConversationService


def test_returns_latest_model_id_for_user_and_tile():
    mock_db = MagicMock()
    chain = mock_db.query.return_value.join.return_value.filter.return_value.order_by.return_value.limit.return_value
    chain.scalar.return_value = "gpt-4o"

    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_last_user_model_for_agent("alice@example.com", "cortana") == "gpt-4o"

    mock_db.close.assert_called_once()


def test_returns_none_when_no_match():
    mock_db = MagicMock()
    chain = mock_db.query.return_value.join.return_value.filter.return_value.order_by.return_value.limit.return_value
    chain.scalar.return_value = None

    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_last_user_model_for_agent("u1", "insights_generation") is None

    mock_db.close.assert_called_once()


def test_returns_none_when_scalar_is_blank_string():
    mock_db = MagicMock()
    chain = mock_db.query.return_value.join.return_value.filter.return_value.order_by.return_value.limit.return_value
    chain.scalar.return_value = "   "

    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_last_user_model_for_agent("u1", "cortana") is None

    mock_db.close.assert_called_once()


def test_query_exception_returns_none_and_closes():
    mock_db = MagicMock()
    mock_db.query.side_effect = RuntimeError("db down")

    with patch("app.storage.conversation_service.SessionLocal", return_value=mock_db):
        assert ConversationService.get_last_user_model_for_agent("u1", "cortana") is None

    mock_db.close.assert_called_once()
