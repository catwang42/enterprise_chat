"""Slack unit tests: ``app.routes.slack`` imports chains that build ``DATABASE_URL`` at import time."""

from unittest.mock import MagicMock


def slack_test_app_config() -> MagicMock:
    """``app_config`` with real strings for :mod:`app.storage.connection` module-level URL."""
    m = MagicMock()
    m.postgres_db_user = "test"
    m.postgres_db_password = "test"
    m.postgres_db_host = "127.0.0.1"
    m.postgres_db_port = "5432"
    m.postgres_db_name = "test"
    m.postgres_max_overflow = 0
    m.postgres_pool_size = 1
    m.postgres_pool_timeout = 30
    m.postgres_pool_recycle = 3600
    m.feature_slack_tile_llm_routing = 1
    m.slack_tile_routing_primary_model = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
    m.slack_tile_routing_fallback_model = "global.anthropic.claude-sonnet-4-6"
    m.is_prod = MagicMock(return_value=False)
    return m
