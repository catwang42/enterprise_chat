"""Unit tests for Redis-backed thread session helpers."""

import sys
from unittest.mock import AsyncMock, patch

import pytest

from app.utils.slack_redis_session import (
    _THREAD_AGENT_KEY_PREFIX,
    _THREAD_SESSION_KEY_PREFIX,
    _THREAD_SESSION_TTL_S,
    _get_thread_agent_type,
    _get_thread_session,
    _set_thread_agent_type,
    _set_thread_session,
)

_MOD_PATH = "app.utils.slack_redis_session"


@pytest.fixture(autouse=True)
def reset_slack_redis_singleton():
    """Avoid cross-test pollution of the module-level Redis client (importlib mode)."""
    mod = sys.modules.get(_MOD_PATH)
    if mod is not None:
        mod._slack_redis_client = None
    yield
    if mod is not None:
        mod._slack_redis_client = None


class TestGetThreadSession:
    @pytest.mark.asyncio
    async def test_returns_stored_value(self):
        mock_client = AsyncMock()
        mock_client.get.return_value = "session-abc"

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            result = await _get_thread_session("1234.5678")

        assert result == "session-abc"
        mock_client.get.assert_awaited_once_with(
            f"{_THREAD_SESSION_KEY_PREFIX}1234.5678"
        )

    @pytest.mark.asyncio
    async def test_returns_empty_when_missing(self):
        mock_client = AsyncMock()
        mock_client.get.return_value = None

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            result = await _get_thread_session("1234.5678")

        assert result == ""

    @pytest.mark.asyncio
    async def test_returns_none_on_redis_error(self):
        mock_client = AsyncMock()
        mock_client.get.side_effect = ConnectionError("refused")

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            result = await _get_thread_session("1234.5678")

        assert result is None

    @pytest.mark.asyncio
    async def test_get_redis_error_clears_singleton_for_reconnect(self):
        redis_mod = sys.modules[_MOD_PATH]
        redis_mod._slack_redis_client = object()
        mock_client = AsyncMock()
        mock_client.get.side_effect = ConnectionError("refused")

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            result = await _get_thread_session("1234.5678")

        assert result is None
        assert redis_mod._slack_redis_client is None


class TestSetThreadSession:
    @pytest.mark.asyncio
    async def test_stores_with_ttl(self):
        mock_client = AsyncMock()

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            await _set_thread_session("1234.5678", "session-abc")

        mock_client.set.assert_awaited_once_with(
            f"{_THREAD_SESSION_KEY_PREFIX}1234.5678",
            "session-abc",
            ex=_THREAD_SESSION_TTL_S,
        )

    @pytest.mark.asyncio
    async def test_ignores_redis_error(self):
        mock_client = AsyncMock()
        mock_client.set.side_effect = ConnectionError("refused")

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            # Should not raise
            await _set_thread_session("1234.5678", "session-abc")

    @pytest.mark.asyncio
    async def test_set_redis_error_clears_singleton_for_reconnect(self):
        redis_mod = sys.modules[_MOD_PATH]
        redis_mod._slack_redis_client = object()
        mock_client = AsyncMock()
        mock_client.set.side_effect = ConnectionError("refused")

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            await _set_thread_session("1234.5678", "session-abc")

        assert redis_mod._slack_redis_client is None


class TestGetThreadAgentType:
    @pytest.mark.asyncio
    async def test_returns_stored_value(self):
        mock_client = AsyncMock()
        mock_client.get.return_value = "cortana"

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            result = await _get_thread_agent_type("1234.5678")

        assert result == "cortana"
        mock_client.get.assert_awaited_once_with(f"{_THREAD_AGENT_KEY_PREFIX}1234.5678")

    @pytest.mark.asyncio
    async def test_returns_empty_when_missing(self):
        mock_client = AsyncMock()
        mock_client.get.return_value = None

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            result = await _get_thread_agent_type("1234.5678")

        assert result == ""

    @pytest.mark.asyncio
    async def test_returns_none_on_redis_error(self):
        mock_client = AsyncMock()
        mock_client.get.side_effect = ConnectionError("refused")

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            result = await _get_thread_agent_type("1234.5678")

        assert result is None


class TestSetThreadAgentType:
    @pytest.mark.asyncio
    async def test_stores_with_ttl(self):
        mock_client = AsyncMock()

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            await _set_thread_agent_type("1234.5678", "cortana")

        mock_client.set.assert_awaited_once_with(
            f"{_THREAD_AGENT_KEY_PREFIX}1234.5678",
            "cortana",
            ex=_THREAD_SESSION_TTL_S,
        )

    @pytest.mark.asyncio
    async def test_ignores_redis_error(self):
        mock_client = AsyncMock()
        mock_client.set.side_effect = ConnectionError("refused")

        with patch(f"{_MOD_PATH}._get_slack_redis", return_value=mock_client):
            await _set_thread_agent_type("1234.5678", "cortana")
