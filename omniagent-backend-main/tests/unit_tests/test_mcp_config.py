"""
Unit tests for MCP Configuration module.

Tests for Ring MCP server configuration following TDD principles.
"""

from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from app.agents.config.mcp_config import (
    MCPConfiguration,
    MCPServerConfig,
    get_mcp_config,
)


class TestRingMCPConfiguration:
    """Tests for Ring MCP server configuration."""

    def test_ring_server_exists_in_configuration(self):
        """Verify 'ring' server is defined in MCPConfiguration."""
        config = MCPConfiguration()
        assert "ring" in config.get_server_ids()

    def test_ring_server_config_properties(self):
        """Verify Ring server has correct configuration properties."""
        config = MCPConfiguration()
        ring_config = config.get_server_config("ring")

        assert ring_config is not None
        assert ring_config.server_id == "ring"
        assert ring_config.name == "Ring Ads Campaign Planning"
        assert "Ads Campaign" in ring_config.description
        assert ring_config.prompt_file == "ring_mcp.md"
        assert ring_config.url_suffix == "/mcp/"

    def test_ring_prompt_path(self):
        """Verify get_prompt_path returns correct path for Ring."""
        config = MCPConfiguration()
        ring_config = config.get_server_config("ring")
        config_dir = Path("/test/config")

        expected_path = config_dir / "mcp_prompts" / "ring_mcp.md"
        assert ring_config.get_prompt_path(config_dir) == expected_path

    def test_ring_server_url_generation(self):
        """Verify get_server_url correctly appends suffix."""
        config = MCPConfiguration()
        ring_config = config.get_server_config("ring")
        base_url = "https://ring-experiment.stg.mngd.int.example-tools.net"

        expected_url = "https://ring-experiment.stg.mngd.int.example-tools.net/mcp/"
        assert ring_config.get_server_url(base_url) == expected_url

    def test_ring_is_valid_server(self):
        """Verify ring is recognized as a valid server."""
        config = MCPConfiguration()
        assert config.is_valid_server("ring") is True

    @patch("app.core.config.app_config")
    def test_ring_url_in_create_server_configs(self, mock_app_config):
        """Verify Ring URL is included in create_server_configs base_urls."""
        mock_app_config.mcp_server_url = "http://grab-data"
        mock_app_config.mcp_midas_url = "http://midas"
        mock_app_config.mcp_hubble_url = "http://hubble"
        mock_app_config.mcp_superset_url = "http://superset"
        mock_app_config.mcp_medallion_url = "http://medallion"
        mock_app_config.mcp_glean_url = "http://glean"
        mock_app_config.mcp_pdw_redshift_url = "http://pdw"
        mock_app_config.mcp_ace_context_url = "http://ace"
        mock_app_config.mcp_atlassian_url = "http://atlassian"
        mock_app_config.mcp_ring_url = "https://ring-experiment.stg.mngd.int.example-tools.net"

        config = MCPConfiguration()
        server_configs = config.create_server_configs()

        assert "ring" in server_configs
        assert server_configs["ring"]["url"] == "https://ring-experiment.stg.mngd.int.example-tools.net/mcp/"
