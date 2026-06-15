"""
Unit tests for corp-gws-mcp backend integration.
"""

import pytest

from app.agents.config.mcp_config import get_mcp_config


class TestMCPRegistry:
    """Tests that corp-gws-mcp is correctly registered in the MCP config."""

    def test_corp_gws_mcp_in_registry(self):
        """corp-gws-mcp must be present in the MCP server registry."""
        cfg = get_mcp_config()
        assert "corp-gws-mcp" in cfg.get_all_servers()

    def test_corp_gws_mcp_requires_auth(self):
        """corp-gws-mcp must have requires_auth=True."""
        cfg = get_mcp_config()
        server = cfg.get_server_config("corp-gws-mcp")
        assert server.requires_auth is True

    def test_corp_gws_mcp_not_enabled_by_default(self):
        """corp-gws-mcp must not be default-on (requires OAuth)."""
        cfg = get_mcp_config()
        server = cfg.get_server_config("corp-gws-mcp")
        assert server.enabled_by_default is False

    def test_corp_gws_mcp_transport_streamable_http(self):
        """corp-gws-mcp must use streamable_http transport."""
        cfg = get_mcp_config()
        server = cfg.get_server_config("corp-gws-mcp")
        assert server.transport == "streamable_http"


class TestInsightsLabYAML:
    """Tests that corp-gws-mcp is correctly configured in Insights Lab YAML."""

    def test_corp_gws_mcp_in_available_mcp_servers(self):
        """corp-gws-mcp must appear in available_mcp_servers."""
        import yaml
        from pathlib import Path
        config_path = Path("app/apps/chat/configs/insights_generation.yaml")
        with open(config_path) as f:
            d = yaml.safe_load(f)
        assert "corp-gws-mcp" in d["available_mcp_servers"]

    def test_corp_gws_mcp_not_in_default_mcp_servers(self):
        """corp-gws-mcp must NOT be in default-on mcp_servers (requires OAuth)."""
        import yaml
        from pathlib import Path
        config_path = Path("app/apps/chat/configs/insights_generation.yaml")
        with open(config_path) as f:
            d = yaml.safe_load(f)
        assert "corp-gws-mcp" not in d.get("mcp_servers", [])


class TestConfig:
    """Tests that corp-gws-mcp config fields are present."""

    def test_mcp_corp_gws_url_has_default(self):
        """mcp_corp_gws_url must default to the PRD endpoint."""
        from app.core.config import app_config
        assert app_config.mcp_corp_gws_url == "http://corp-gws-mcp.example.stg.mesh.internal:15051"

    def test_no_google_oauth_credentials_for_gws_mcp(self):
        """corp-gws-mcp must NOT have client_id/secret in config (uses dynamic registration)."""
        from app.core.config import AppConfig
        assert not hasattr(AppConfig, "corp_gws_mcp_client_id")
        assert not hasattr(AppConfig, "corp_gws_mcp_client_secret")


class TestCorpGWSMCPOAuthService:
    """Tests for CorpGWSMCPOAuthService."""

    def test_service_singleton_exists(self):
        """The module-level singleton must be importable."""
        from app.core.corp_gws_mcp_oauth_service import corp_gws_mcp_oauth_service, CorpGWSMCPOAuthService
        assert isinstance(corp_gws_mcp_oauth_service, CorpGWSMCPOAuthService)

    def test_generate_pkce_pair_produces_valid_challenge(self):
        """PKCE verifier and challenge must be non-empty and different."""
        from app.core.corp_gws_mcp_oauth_service import corp_gws_mcp_oauth_service
        verifier, challenge = corp_gws_mcp_oauth_service.generate_pkce_pair()
        assert verifier
        assert challenge
        assert verifier != challenge

    def test_well_known_url_uses_base_url(self):
        """Well-known URL must be derived from mcp_corp_gws_url config."""
        from app.core.corp_gws_mcp_oauth_service import corp_gws_mcp_oauth_service
        url = corp_gws_mcp_oauth_service.get_well_known_url()
        assert url.endswith("/.well-known/oauth-authorization-server")
        assert "corp-gws-mcp" in url

    @pytest.mark.asyncio
    async def test_discover_endpoints_parses_metadata(self):
        """discover_endpoints must store authorization, token, and registration endpoints."""
        from unittest.mock import AsyncMock, MagicMock, patch
        from app.core.corp_gws_mcp_oauth_service import CorpGWSMCPOAuthService
        service = CorpGWSMCPOAuthService()

        mock_metadata = {
            "authorization_endpoint": "https://example.com/auth",
            "token_endpoint": "https://example.com/token",
            "registration_endpoint": "https://example.com/register",
        }

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_response = MagicMock()
            mock_response.json.return_value = mock_metadata
            mock_response.raise_for_status = MagicMock()
            mock_client = MagicMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_client_cls.return_value = mock_client

            result = await service.discover_endpoints()

        assert result["authorization_endpoint"] == "https://example.com/auth"
        assert service._token_endpoint == "https://example.com/token"
        assert service._registration_endpoint == "https://example.com/register"


class TestOAuthRoute:
    """Tests for the corp-gws-mcp OAuth route module."""

    def test_router_has_correct_prefix(self):
        """Router prefix must be /auth/corp-gws-mcp."""
        from app.routes.corp_gws_mcp_oauth import router
        assert router.prefix == "/auth/corp-gws-mcp"

    def test_store_gws_mcp_tokens_callable(self):
        """_store_gws_mcp_tokens must be importable (smoke test)."""
        from app.routes.corp_gws_mcp_oauth import _store_gws_mcp_tokens
        assert callable(_store_gws_mcp_tokens)

    def test_callback_request_model(self):
        """CallbackRequest must accept code and state fields."""
        from app.routes.corp_gws_mcp_oauth import CallbackRequest
        req = CallbackRequest(code="abc", state="xyz")
        assert req.code == "abc"
        assert req.state == "xyz"


class TestTokenInjection:
    """Tests that gws_token flows correctly through the MCP connection stack."""

    def test_create_all_server_configs_accepts_gws_token(self):
        """create_all_server_configs must accept gws_token without error."""
        from app.agents.services.mcp_connection_service import MCPConnectionService
        import inspect
        sig = inspect.signature(MCPConnectionService.create_all_server_configs)
        assert "gws_token" in sig.parameters

    def test_mcp_selector_wrapper_accepts_gws_token(self):
        """mcp_selector.create_all_server_configs wrapper must accept gws_token."""
        from app.agents.mcp_selector import create_all_server_configs
        import inspect
        sig = inspect.signature(create_all_server_configs)
        assert "gws_token" in sig.parameters

    def test_corp_gws_mcp_in_oauth_token_fetchers(self):
        """corp-gws-mcp must be in oauth_token_fetchers so get_tokens_for_servers works."""
        from app.agents.services.mcp_auth_service import MCPAuthService
        assert hasattr(MCPAuthService, "get_gws_token")
        assert callable(MCPAuthService.get_gws_token)

    def test_gws_none_token_does_not_break_existing_servers(self):
        """Passing gws_token=None must not affect configs for other servers."""
        from app.agents.services.mcp_connection_service import MCPConnectionService
        from unittest.mock import patch, MagicMock

        mock_config = MagicMock()
        mock_config.get_all_servers.return_value = {}
        mock_config.create_server_configs.return_value = {}

        with patch("app.agents.services.mcp_connection_service.get_mcp_config", return_value=mock_config):
            result = MCPConnectionService.create_all_server_configs(
                midas_token="tok",
                gws_token=None,
            )
        mock_config.create_server_configs.assert_called_once()
        call_kwargs = mock_config.create_server_configs.call_args[0][0]
        assert call_kwargs.get("corp-gws-mcp") is None
        assert call_kwargs.get("midas") == "tok"

    def test_instruction_service_corp_gws_mcp_branch(self):
        """mcp_instruction_service must route corp-gws-mcp token correctly in token_map."""
        from pathlib import Path
        source = Path("app/agents/services/mcp_instruction_service.py").read_text()
        assert 'server_id == "corp-gws-mcp"' in source, \
            "Missing elif branch for corp-gws-mcp in mcp_instruction_service.py"
        assert 'token_map["corp-gws-mcp"] = server_token' in source, \
            "corp-gws-mcp elif branch must assign server_token to token_map"
