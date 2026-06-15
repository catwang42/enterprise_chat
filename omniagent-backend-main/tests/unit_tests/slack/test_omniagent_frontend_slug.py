"""Unit tests for :func:`app.routes.slack._omniagent_frontend_slug`."""

import sys
from unittest.mock import MagicMock, patch

import pytest

from tests.unit_tests.slack.conftest import slack_test_app_config


def _make_app_stub(slug: str) -> MagicMock:
    stub = MagicMock()
    stub._base_config = MagicMock()
    stub._base_config.slug = slug
    return stub


@pytest.fixture(scope="module")
def pending_slack_module():
    """Load ``app.routes.slack`` with Slack/Bolt mocked (same pattern as mention handler tests)."""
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


def test_empty_agent_name_returns_insights(pending_slack_module):
    assert pending_slack_module._omniagent_frontend_slug("") == "insights"


def test_whitespace_only_returns_insights(pending_slack_module):
    assert pending_slack_module._omniagent_frontend_slug("   ") == "insights"


def test_known_slug_dict_hit_insights_generation(pending_slack_module):
    with patch("app.apps.registry.portal_registry.get_app", return_value=_make_app_stub("insights")):
        assert pending_slack_module._omniagent_frontend_slug("insights_generation") == "insights"


def test_known_slug_dict_hit_country_insights(pending_slack_module):
    with patch("app.apps.registry.portal_registry.get_app", return_value=_make_app_stub("country-insights")):
        assert pending_slack_module._omniagent_frontend_slug("country_insights") == "country-insights"


def test_unknown_agent_uses_underscore_to_hyphen(pending_slack_module):
    with patch("app.apps.registry.portal_registry.get_app", return_value=None):
        assert pending_slack_module._omniagent_frontend_slug("new_tile") == "new-tile"
