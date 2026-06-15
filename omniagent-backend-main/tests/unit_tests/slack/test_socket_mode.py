"""Unit tests for the simplified multi-pod start_socket_mode."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.routes.slack import start_socket_mode


class TestStartSocketMode:
    @pytest.mark.asyncio
    async def test_creates_handler_and_starts(self):
        mock_handler = AsyncMock()
        mock_handler.start_async = AsyncMock(return_value=None)

        with (
            patch("app.routes.slack._bolt_app", MagicMock()),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch(
                "slack_bolt.adapter.socket_mode.async_handler.AsyncSocketModeHandler",
                return_value=mock_handler,
            ),
        ):
            mock_cfg.slack_app_token = "xapp-test"
            # start_async returns immediately (None), then the while loop
            # creates a new handler — the second start_async raises to exit.
            mock_handler.start_async = AsyncMock(
                side_effect=[None, asyncio.CancelledError()]
            )
            with pytest.raises(asyncio.CancelledError):
                await start_socket_mode()

        assert mock_handler.start_async.await_count >= 1

    @pytest.mark.asyncio
    async def test_skips_when_no_token(self):
        mock_handler_cls = MagicMock()

        with (
            patch("app.routes.slack._bolt_app", MagicMock()),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch(
                "slack_bolt.adapter.socket_mode.async_handler.AsyncSocketModeHandler",
                mock_handler_cls,
            ),
        ):
            mock_cfg.slack_app_token = ""
            await start_socket_mode()

        mock_handler_cls.assert_not_called()

    @pytest.mark.asyncio
    async def test_restarts_on_crash(self):
        mock_handler = AsyncMock()

        with (
            patch("app.routes.slack._bolt_app", MagicMock()),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.routes.slack._SOCKET_MODE_RESTART_BACKOFF_S", 0),
            patch(
                "slack_bolt.adapter.socket_mode.async_handler.AsyncSocketModeHandler",
                return_value=mock_handler,
            ),
        ):
            mock_cfg.slack_app_token = "xapp-test"
            # First call crashes, second call succeeds then third crashes with
            # CancelledError to exit the loop.
            mock_handler.start_async = AsyncMock(
                side_effect=[
                    RuntimeError("ws disconnected"),
                    None,
                    asyncio.CancelledError(),
                ]
            )
            with pytest.raises(asyncio.CancelledError):
                await start_socket_mode()

        # Handler was called 3 times (crash, success, cancel)
        assert mock_handler.start_async.await_count == 3
