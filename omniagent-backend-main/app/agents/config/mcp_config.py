"""
MCP Configuration Module

This module defines the configuration for all Model Context Protocol (MCP) servers,
including file mappings, metadata, server capabilities, and connection configuration.
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class MCPServerConfig:
    """Configuration for a single MCP server."""

    server_id: str
    name: str
    description: str
    prompt_file: str
    capabilities: list[str]
    enabled_by_default: bool = True
    # Connection configuration
    url_suffix: str = "/mcp"  # Suffix to append to base URL
    transport: str = "streamable_http"
    requires_auth: bool = False
    auth_header_format: str = "Bearer {token}"  # Format string for auth header

    def get_prompt_path(self, config_dir: Path) -> Path:
        """Get the full path to the prompt file for this MCP server."""
        return config_dir / "mcp_prompts" / self.prompt_file

    def get_server_url(self, base_url: str) -> str:
        """Get the complete server URL by combining base URL with suffix."""
        return base_url + self.url_suffix

    def get_server_config_dict(self, base_url: str, auth_token: str | None = None) -> dict:
        """Get the complete server configuration dictionary for MCP client."""
        config = {
            "url": self.get_server_url(base_url),
            "transport": self.transport,
        }

        if self.requires_auth and auth_token:
            auth_header = self.auth_header_format.format(token=auth_token)
            config["headers"] = {"Authorization": auth_header}
        elif self.requires_auth and not auth_token:
            # Add empty headers dict if auth required but no token provided
            config["headers"] = {}

        return config


class MCPConfiguration:
    """Central configuration for all MCP servers."""

    def __init__(self):
        """Initialize MCP configuration with all available servers."""
        self._servers = {
            "grab-data": MCPServerConfig(
                server_id="grab-data",
                name="Enterprise Data Analytics",
                description="Data Lake analytics and query capabilities",
                prompt_file="grab_data_mcp.md",
                capabilities=[
                    "get_table_definition",
                    "run_presto_query",
                    "list_uploaded_files",
                    "read_uploaded_file",
                    "python_visualization",
                ],
                enabled_by_default=True,
                url_suffix="/mcp/",  # No trailing slash for grab-data
                requires_auth=False,
            ),
            "hubble": MCPServerConfig(
                server_id="hubble",
                name="Hubble Data Exploration",
                description="Advanced data discovery and catalog exploration",
                prompt_file="hubble_mcp.md",
                capabilities=[
                    "search_entity",
                    "get_entity",
                    "get_table_definition",
                    "run_presto_query",
                    "get_user_info",
                ],
                enabled_by_default=True,
                url_suffix="/mcp/",  # Trailing slash for hubble
                requires_auth=True,
                auth_header_format="Bearer {token}",
            ),
            "midas": MCPServerConfig(
                server_id="midas",
                name="Midas Metrics",
                description="Business metrics and KPI analysis platform",
                prompt_file="midas_mcp.md",
                capabilities=[
                    "search_metric",
                    "get_metric_info",
                    "get_metric_data",
                    "get_current_date",
                    "get_time_dimensions",
                    "run_rca_analysis",
                    "get_dashboard_info",
                    "get_dashboard_data",
                ],
                enabled_by_default=True,
                url_suffix="/mcp/",  # Trailing slash for midas
                requires_auth=True,
                auth_header_format="Bearer {token}",
            ),
            "superset": MCPServerConfig(
                server_id="superset",
                name="Superset Data Exploration",
                description="Advanced data discovery and catalog exploration",
                prompt_file="superset_mcp.md",
                capabilities=[],
                enabled_by_default=True,
                url_suffix="/mcp/",  # Trailing slash for superset
                requires_auth=True,
                auth_header_format="Bearer {token}",
            ),
            "medallion": MCPServerConfig(
                server_id="medallion",
                name="Medallion Data Exploration",
                description="Advanced data discovery and catalog exploration",
                prompt_file="medallion_mcp.md",
                capabilities=[],
                enabled_by_default=True,
                url_suffix="/mcp",  # No trailing slash for medallion
                requires_auth=False,
            ),
            "glean": MCPServerConfig(
                server_id="glean",
                name="Glean Knowledge Search",
                description="Company knowledge base and document search powered by AI",
                prompt_file="glean_mcp.md",
                capabilities=["chat", "search", "read_document"],
                enabled_by_default=True,
                url_suffix="/mcp/default",  # Glean uses /mcp/default endpoint
                requires_auth=True,
                auth_header_format="Bearer {token}",
            ),
            "pdw-redshift": MCPServerConfig(
                server_id="pdw-redshift",
                name="PDW Redshift",
                description="Secure, self-service access to the People Data Warehouse (PDW)",
                prompt_file="pdw_redshift_mcp.md",
                capabilities=["execute_sql", "analyze_table", "get_execution_plan"],
                enabled_by_default=True,
                url_suffix="/mcp",
                requires_auth=True,
                auth_header_format="Bearer {token}",
            ),
            "atlassian": MCPServerConfig(
                server_id="atlassian",
                name="Atlassian Workspace",
                description="Access to Jira, Confluence, and other Atlassian workspace tools via Rovo MCP",
                prompt_file="atlassian_mcp.md",
                capabilities=[
                    # Capabilities will be discovered from the server
                    # Common capabilities include: jira search, confluence search, etc.
                ],
                enabled_by_default=True,
                url_suffix="/v1/mcp",  # Atlassian MCP endpoint (NOT /v1/sse)
                requires_auth=True,  # OAuth 2.1 authentication required
                auth_header_format="Bearer {token}",
            ),
            "slack-mcp": MCPServerConfig(
                server_id="slack-mcp",
                name="Slack Workspace",
                description="Search messages, read channels, find users and files in the company Slack workspace",
                prompt_file="slack_mcp.md",
                capabilities=[
                    # Capabilities discovered dynamically from server
                    # Includes: search messages/files/users, read channels/threads, canvases
                ],
                enabled_by_default=True,
                url_suffix="/mcp",  # Slack MCP endpoint
                requires_auth=True,  # OAuth 2.0 with confidential client
                auth_header_format="Bearer {token}",
            ),
            "gitlab-mcp": MCPServerConfig(
                server_id="gitlab-mcp",
                name="GitLab",
                description="Access GitLab merge requests, pipelines, code search, and file content",
                prompt_file="gitlab_mcp.md",
                capabilities=[
                    # Capabilities discovered dynamically from the mcp-gitlab server.
                    # Includes: merge requests, pipelines, code search, file content, comments
                ],
                enabled_by_default=True,
                url_suffix="/mcp",
                requires_auth=True,  # MCP OAuth 2.1 with PKCE and dynamic client registration
                auth_header_format="Bearer {token}",
            ),
            "ring": MCPServerConfig(
                server_id="ring",
                name="Ring Ads Campaign Planning",
                description="Ads Campaign planning tools for Sales Account Managers",
                prompt_file="ring_mcp.md",
                capabilities=[
                    # Capabilities will be discovered from the server
                ],
                enabled_by_default=True,
                url_suffix="/mcp",
                requires_auth=True,
                auth_header_format="Bearer {token}",
            ),
            "corp-gws-mcp": MCPServerConfig(
                server_id="corp-gws-mcp",
                name="Google Workspace",
                description="Interact with Google Calendar, Gmail, Docs, Sheets, Slides, Drive, Contacts, and Tasks on behalf of the user",
                prompt_file="corp_gws_mcp.md",
                capabilities=[],  # Discovered dynamically from server
                enabled_by_default=True,  # Opt-in — requires OAuth,
                url_suffix="/mcp",
                transport="streamable_http",
                requires_auth=True,
                auth_header_format="Bearer {token}",
            ),
        }

        # General MCP guidelines configuration
        self.general_guidelines_file = "general_mcp.md"

    def get_server_config(self, server_id: str) -> MCPServerConfig | None:
        """Get configuration for a specific MCP server."""
        return self._servers.get(server_id)

    def get_all_servers(self) -> dict[str, MCPServerConfig]:
        """Get all available MCP server configurations."""
        return self._servers.copy()

    def get_enabled_servers(self, server_ids: list[str]) -> dict[str, MCPServerConfig]:
        """Get configurations for specific enabled servers."""
        return {
            server_id: config
            for server_id, config in self._servers.items()
            if server_id in server_ids
        }

    def get_server_ids(self) -> list[str]:
        """Get list of all available server IDs."""
        return list(self._servers.keys())

    def get_default_enabled_servers(self) -> set[str]:
        """Get set of servers that are enabled by default."""
        return {
            server_id
            for server_id, config in self._servers.items()
            if config.enabled_by_default
        }

    def get_prompt_files_for_servers(self, server_ids: list[str], config_dir: Path) -> list[Path]:
        """Get list of prompt file paths for specified servers."""
        files = []
        for server_id in server_ids:
            if server_id in self._servers:
                files.append(self._servers[server_id].get_prompt_path(config_dir))
        return files

    def get_general_guidelines_path(self, config_dir: Path) -> Path:
        """Get path to general MCP guidelines file."""
        return config_dir / "mcp_prompts" / self.general_guidelines_file

    def add_server(self, config: MCPServerConfig) -> None:
        """Add a new MCP server configuration."""
        self._servers[config.server_id] = config

    def is_valid_server(self, server_id: str) -> bool:
        """Check if a server ID is valid/known."""
        return server_id in self._servers

    def create_server_configs(self, auth_tokens: dict[str, str | None] = None) -> dict[str, dict]:
        """
        Create complete server configurations for all servers.

        Args:
            auth_tokens: Dictionary mapping server_id to auth tokens
                        e.g., {"midas": "token123", "hubble": "token456"}

        Returns:
            Dictionary mapping server names to their complete configurations
        """
        from app.core.config import app_config

        auth_tokens = auth_tokens or {}
        configs = {}

        # Get base URLs from app config
        base_urls = {
            "grab-data": app_config.mcp_server_url,
            "midas": app_config.mcp_midas_url,
            "hubble": app_config.mcp_hubble_url,
            "superset": app_config.mcp_superset_url,
            "medallion": app_config.mcp_medallion_url,
            "glean": app_config.mcp_glean_url,
            "pdw-redshift": app_config.mcp_pdw_redshift_url,
            "ace-context": app_config.mcp_ace_context_url,
            "atlassian": app_config.mcp_atlassian_url,
            "slack-mcp": "https://mcp.slack.com",
            "gitlab-mcp": app_config.mcp_gitlab_url,
            "ring": app_config.mcp_ring_url,
            "corp-gws-mcp": app_config.mcp_corp_gws_url,
        }

        for server_id, server_config in self._servers.items():
            base_url = base_urls.get(server_id)
            if base_url:
                auth_token = auth_tokens.get(server_id)
                configs[server_id] = server_config.get_server_config_dict(
                    base_url, auth_token
                )

        return configs


# Global MCP configuration instance
mcp_config = MCPConfiguration()


def get_mcp_config() -> MCPConfiguration:
    """Get the global MCP configuration instance."""
    return mcp_config


def get_mcp_file_mapping(config_dir: Path) -> dict[str, Path]:
    """
    Get mapping of server IDs to their prompt file paths.

    Args:
        config_dir: Base configuration directory path

    Returns:
        Dictionary mapping server IDs to their prompt file paths
    """
    config = get_mcp_config()
    return {
        server_id: server_config.get_prompt_path(config_dir)
        for server_id, server_config in config.get_all_servers().items()
    }


def get_mcp_server_capabilities(server_id: str) -> list[str]:
    """
    Get the capabilities/tools available for a specific MCP server.

    Args:
        server_id: The MCP server identifier

    Returns:
        List of capability names for the server
    """
    config = get_mcp_config()
    server_config = config.get_server_config(server_id)
    return server_config.capabilities if server_config else []


def validate_mcp_servers(server_ids: list[str]) -> tuple[list[str], list[str]]:
    """
    Validate a list of MCP server IDs.

    Args:
        server_ids: List of server IDs to validate

    Returns:
        Tuple of (valid_servers, invalid_servers)
    """
    config = get_mcp_config()
    valid = []
    invalid = []

    for server_id in server_ids:
        if config.is_valid_server(server_id):
            valid.append(server_id)
        else:
            invalid.append(server_id)

    return valid, invalid
