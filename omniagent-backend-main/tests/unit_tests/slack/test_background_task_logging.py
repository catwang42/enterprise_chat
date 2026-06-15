"""Tests for Slack fire-and-forget background task logging."""

import logging
from unittest.mock import MagicMock

import pytest

from app.routes.slack import _log_slack_background_task_done


class TestLogSlackBackgroundTaskDone:
    def test_warning_includes_exc_info_for_failed_task(self, caplog: pytest.LogCaptureFixture) -> None:
        exc = ValueError("boom")
        task = MagicMock()
        task.cancelled.return_value = False
        task.exception.return_value = exc

        with caplog.at_level(logging.WARNING, logger="app.routes.slack"):
            _log_slack_background_task_done(task)

        assert len(caplog.records) == 1
        assert caplog.records[0].exc_info is not None
        assert caplog.records[0].exc_info[1] is exc

    def test_cancelled_task_logs_nothing(self, caplog: pytest.LogCaptureFixture) -> None:
        task = MagicMock()
        task.cancelled.return_value = True

        with caplog.at_level(logging.WARNING, logger="app.routes.slack"):
            _log_slack_background_task_done(task)

        assert caplog.records == []
