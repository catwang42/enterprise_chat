"""
MCP Connection Service

This service handles all MCP server connections, configuration, and tool retrieval operations.
It breaks the circular dependency between mcp_selector.py and adk_agent.py by
providing a centralized connection interface.
"""

import asyncio
import logging
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

from app.agents.config.mcp_config import get_mcp_config
from app.core.config import app_config

logger = logging.getLogger(__name__)


class MCPConnectionService:
    """Service for handling MCP server connections and tool retrieval."""

    @staticmethod
    async def try_connect_to_mcp_server(server_name: str, server_config: dict) -> tuple[Any | None, list]:
        """
        Attempt to connect to an MCP server and retrieve its tools.

        Args:
            server_name: Name of the MCP server to connect to
            server_config: Configuration dictionary for the server

        Returns:
            Tuple of (client, tools) where client is the MCP client instance
            and tools is a list of available tools. Returns (None, []) on failure.
        """
        try:
            # Create MCP client for this specific server.
            # NOTE: never log server_config directly - it contains Authorization headers.
            logger.debug(
                "🔌 MCPConnectionService.try_connect_to_mcp_server: Creating MCP client for %s "
                "(url=%s, transport=%s, auth=%s)",
                server_name,
                server_config.get("url"),
                server_config.get("transport"),
                "yes" if server_config.get("headers") else "no",
            )
            single_server_config = {server_name: server_config}
            client = MultiServerMCPClient(single_server_config)

            # Get available tools from the server (this will handle connection automatically)
            tools = await client.get_tools()
            logger.debug(f"🔌 MCPConnectionService.try_connect_to_mcp_server: Got {len(tools)} tools for {server_name}")

            # Return the client and tools
            return client, tools

        except asyncio.CancelledError:
            # Re-raise cancellations without logging
            raise
        except BaseExceptionGroup as eg:
            # Extract the actual exception from TaskGroup/ExceptionGroup
            root_cause = eg.exceptions[0] if eg.exceptions else eg
            logger.error(f"MCP connection failed for {server_name}: {root_cause}", exc_info=root_cause)
            return None, []
        except Exception as e:
            logger.error(f"MCP connection failed for {server_name}: {e}", exc_info=True)
            return None, []

    @staticmethod
    async def close_mcp_clients(clients: list[Any]) -> None:
        """
        Close MCP client connections gracefully.

        Args:
            clients: List of MCP client instances to close
        """
        if not clients:
            return

        for i, client in enumerate(clients):
            try:
                if hasattr(client, "cleanup") and callable(client.cleanup):
                    await client.cleanup()
                else:
                    pass
            except Exception as e:
                logger.warning(f"❌ Error closing MCP client {i + 1}: {e}")

    @staticmethod
    def create_namespaced_tool(original_tool: Any, new_name: str, server_name: str) -> Any:
        """
        Create a copy of a tool with a new namespaced name to avoid conflicts.

        Args:
            original_tool: The original tool object to copy
            new_name: The new namespaced name for the tool
            server_name: Name of the server this tool comes from

        Returns:
            A new tool object with the updated name and description
        """
        try:
            # Create a copy of the tool with the new name
            tool_copy = type(original_tool)(
                name=new_name,
                description=f"[{server_name}] {getattr(original_tool, 'description', 'No description')}",
                func=getattr(original_tool, "func", None),
                args_schema=getattr(original_tool, "args_schema", None)
            )

            return tool_copy

        except Exception as e:
            logger.error(f"❌ Failed to create namespaced tool {new_name}: {e}")
            # Return original tool as fallback
            return original_tool

    @classmethod
    async def test_server_connection(cls, server_name: str, server_config: dict) -> dict[str, Any]:
        """
        Test connection to a single MCP server and return status information.

        Args:
            server_name: Name of the MCP server to test
            server_config: Configuration dictionary for the server

        Returns:
            Dictionary with connection status and tool information
        """
        try:
            client, tools = await cls.try_connect_to_mcp_server(server_name, server_config)

            if client and tools:
                # Clean up the test connection
                await cls.close_mcp_clients([client])

                return {
                    "available": True,
                    "error_message": None,
                    "tools": tools,
                    "tool_count": len(tools)
                }

            return {
                "available": False,
                "error_message": "Failed to connect or retrieve tools",
                "tools": None,
                "tool_count": 0
            }

        except Exception as e:
            error_msg = f"Connection error: {e!s}"
            logger.error(f"❌ {server_name}: {error_msg}")

            return {
                "available": False,
                "error_message": error_msg,
                "tools": None,
                "tool_count": 0
            }

    @classmethod
    async def batch_test_connections(cls, server_configs: dict[str, dict]) -> dict[str, dict[str, Any]]:
        """
        Test connections to multiple MCP servers in batch.

        Args:
            server_configs: Dictionary mapping server names to their configurations

        Returns:
            Dictionary mapping server names to their connection status
        """
        results = {}

        for server_name, server_config in server_configs.items():
            results[server_name] = await cls.test_server_connection(server_name, server_config)

        return results

    # ============== CONFIGURATION METHODS ==============

    @staticmethod
    def get_fallback_default_mcps() -> list[str]:
        """
        Get fallback default MCP server names using the MCP configuration.

        Returns:
            List of MCP server names that should be enabled by default as fallback
        """
        try:
            # Get default servers from MCP configuration
            mcp_config = get_mcp_config()
            default_servers = mcp_config.get_default_enabled_servers()

            # Convert to list for consistency with return type
            fallback_mcps = list(default_servers)
            return fallback_mcps

        except Exception as e:
            logger.error(f"Error getting fallback defaults from MCP config: {e}")
            # Fallback to tile config if MCP config fails
            try:
                from app.agents.config.permissions import get_default_mcp_servers
                default_servers = get_default_mcp_servers()
                fallback_mcps = list(default_servers)
                logger.warning(f"⚠️ FALLBACK: MCP config failed, using tile config fallback: {fallback_mcps}")
                return fallback_mcps
            except Exception as tile_error:
                logger.error(f"Tile config fallback also failed: {tile_error}")
                # Return empty list if all config fails - let the system handle gracefully
                logger.warning("⚠️ FALLBACK: All config failed, returning empty MCP list (system will handle gracefully)")
                return []

    @staticmethod
    def get_default_mcps_for_agent_type(agent_type) -> list[str]:
        """
        Get the default MCP server names that should be enabled for a specific agent type.

        Args:
            agent_type: The AgentType enum value

        Returns:
            List of MCP server names that should be enabled by default for this agent type
        """
        try:
            # Get the MCP servers defined for this agent type in tile_config.py
            from app.services.agent_service import agent_service
            enabled_servers = agent_service.get_enabled_mcp_servers(agent_type if isinstance(agent_type, str) else agent_type.get_agent_name())

            # Convert to list and return directly - no mapping needed
            default_servers = list(enabled_servers)
            return default_servers

        except Exception as e:
            logger.error(f"Error getting default MCPs for agent type {agent_type}: {e}")
            fallback_mcps = MCPConnectionService.get_fallback_default_mcps()
            return fallback_mcps

    @staticmethod
    def get_enabled_mcp_servers(
        enabled_mcps: list[str] | None = None,
        agent_type=None,
        mcp_ranking: list[dict] | None = None,
        tool_selections: dict[str, list[str]] | None = None
    ) -> list[str]:
        """
        Get the list of MCP server names to connect to.

        Args:
            enabled_mcps: List of enabled MCP server names from the sidebar
            agent_type: The AgentType enum to use for default configuration
            mcp_ranking: Ranking information for enabled MCPs with id and rank fields
            tool_selections: Optional dictionary mapping server names to lists of selected tool names

        Returns:
            List of MCP server names to connect to
        """
        # Determine which MCPs to connect to based on sidebar selection
        if enabled_mcps is None:
            if agent_type:
                # Use agent type specific defaults from tile_config.py
                enabled_mcps = MCPConnectionService.get_default_mcps_for_agent_type(agent_type)
                logger.warning(f"⚠️ FALLBACK: No MCP selection provided, using agent type ({agent_type.value}) defaults: {enabled_mcps}")
            else:
                # Backward compatibility fallback
                enabled_mcps = MCPConnectionService.get_fallback_default_mcps()
                logger.warning("⚠️ FALLBACK: No MCP selection or agent type provided, using fallback defaults for backward compatibility")

        # No filtering needed - frontend now sends actual server names
        # Just validate that we have a valid list
        if not isinstance(enabled_mcps, list):
            logger.warning(f"⚠️ FALLBACK: Invalid enabled_mcps type: {type(enabled_mcps)}, converting to list")
            enabled_mcps = list(enabled_mcps) if enabled_mcps else []

        return enabled_mcps

    @staticmethod
    def create_all_server_configs(
        midas_token: str | None = None,
        hubble_token: str | None = None,
        superset_token: str | None = None,
        glean_token: str | None = None,
        pdw_redshift_token: str | None = None,
        atlassian_token: str | None = None,
        slack_token: str | None = None,
        gitlab_mcp_token: str | None = None,
        ring_token: str | None = None,
        gws_token: str | None = None,
    ) -> dict[str, dict]:
        """
        Create configuration for all possible MCP servers using centralized configuration.

        Args:
            midas_token: Authentication token for Midas MCP server
            hubble_token: Authentication token for Hubble MCP server
            superset_token: Authentication token for Superset MCP server
            glean_token: Authentication token for Glean MCP server
            pdw_redshift_token: Authentication token for PDW Redshift MCP server
            atlassian_token: Authentication token for Atlassian Rovo MCP server
            slack_token: Authentication token for Slack MCP server
            gitlab_mcp_token: Authentication token for GitLab MCP server
            ring_token: Authentication token for Ring MCP server
            gws_token: Authentication token for corp-gws-mcp server

        Returns:
            Dictionary mapping server names to their configurations
        """
        try:
            # Get centralized MCP configuration
            mcp_config = get_mcp_config()

            # Prepare auth tokens dictionary
            auth_tokens = {
                "midas": midas_token,
                "hubble": hubble_token,
                "superset": superset_token,
                "glean": glean_token,
                "pdw-redshift": pdw_redshift_token,
                "atlassian": atlassian_token,
                "slack-mcp": slack_token,
                "gitlab-mcp": gitlab_mcp_token,
                "corp-gws-mcp": gws_token,
                "medallion": None,
                "grab-data": None,  # grab-data doesn't require auth
                "ring": ring_token,
            }

            # Create server configurations using centralized config
            server_configs = mcp_config.create_server_configs(auth_tokens)

            return server_configs

        except Exception as e:
            logger.error(f"Error creating server configs from centralized configuration: {e}")
            # Fallback to old hardcoded method if centralized config fails
            logger.warning("Falling back to hardcoded server configuration")
            return MCPConnectionService._create_fallback_server_configs(midas_token, hubble_token, superset_token, glean_token, pdw_redshift_token, ring_token)

    @staticmethod
    def _create_fallback_server_configs(
        midas_token: str | None = None,
        hubble_token: str | None = None,
        superset_token: str | None = None,
        glean_token: str | None = None,
        pdw_redshift_token: str | None = None,
        ring_token: str | None = None
    ) -> dict[str, dict]:
        """
        Fallback method to create server configs using hardcoded values.
        This is kept for backward compatibility in case centralized config fails.
        """
        from app.agents.services.mcp_auth_service import MCPAuthService

        _auth_service = MCPAuthService()

        # Configure URLs based on what actually works (reverse proxy/load balancer differences)
        # grab-data (analytics-unified-mcp-server): works with "/mcp" (no trailing slash)
        server_url = app_config.mcp_server_url + "/mcp/"

        # midas: works with "/mcp/" (with trailing slash) - has reverse proxy that expects this
        midas_url = app_config.mcp_midas_url + "/mcp/"
        hubble_url = app_config.mcp_hubble_url + "/mcp/"
        superset_url = app_config.mcp_superset_url + "/mcp/"
        glean_url = app_config.mcp_glean_url + "/mcp/default"  # Glean uses /mcp/default endpoint
        medallion_url = app_config.mcp_medallion_url + "/mcp"
        pdw_redshift_url = app_config.mcp_pdw_redshift_url + "/mcp/"
        ring_url = app_config.mcp_ring_url + "/mcp/"

        return {
            "grab-data": {
                "url": server_url,
                "transport": "streamable_http",
            },
            "midas": {
                "url": midas_url,
                "transport": "streamable_http",
                "headers": _auth_service.create_auth_headers("midas", midas_token)
            },
            "hubble": {
                "url": hubble_url,
                "transport": "streamable_http",
                "headers": _auth_service.create_auth_headers("hubble", hubble_token)
            },
            "superset": {
                "url": superset_url,
                "transport": "streamable_http",
                "headers": _auth_service.create_auth_headers("superset", superset_token)
            },
            "glean": {
                "url": glean_url,
                "transport": "streamable_http",
                "headers": _auth_service.create_auth_headers("glean", glean_token)
            },
            "medallion": {
                "url": medallion_url,
                "transport": "streamable_http",
            },
            "pdw-redshift": {
                "url": pdw_redshift_url,
                "transport": "streamable_http",
                "headers": _auth_service.create_auth_headers("pdw-redshift", pdw_redshift_token)
            },
            "ring": {
                "url": ring_url,
                "transport": "streamable_http",
                "headers": _auth_service.create_auth_headers("ring", ring_token)
            }
        }

    @staticmethod
    def filter_server_configs(all_server_configs: dict[str, dict], enabled_mcp_servers: list[str]) -> dict[str, dict]:
        """
        Filter server configurations to only include enabled ones.

        Args:
            all_server_configs: Dictionary of all possible server configurations
            enabled_mcp_servers: List of enabled MCP server names

        Returns:
            Filtered dictionary containing only enabled server configurations
        """
        server_configs = {
            server_name: config
            for server_name, config in all_server_configs.items()
            if server_name in enabled_mcp_servers
        }

        if not server_configs:
            logger.warning("⚠️ No MCP servers enabled in sidebar - agent will only have local tools")

        return server_configs

    @staticmethod
    def get_default_enabled_mcps(agent_type=None) -> list[str]:
        """
        Get the default list of enabled MCP server names.

        Args:
            agent_type: The AgentType enum to use for defaults. If None, uses fallback defaults.

        Returns:
            List of default enabled MCP server names
        """
        if agent_type:
            return MCPConnectionService.get_default_mcps_for_agent_type(agent_type)
        return MCPConnectionService.get_fallback_default_mcps()

    @staticmethod
    def is_mcp_server_available(server_name: str) -> bool:
        """
        Check if a server name corresponds to an available MCP server.

        Args:
            server_name: The MCP server name

        Returns:
            True if the server name is in the known list of MCP servers, False otherwise
        """
        try:
            mcp_config = get_mcp_config()
            return mcp_config.is_valid_server(server_name)
        except Exception as e:
            logger.warning(f"Error checking server availability via MCP config: {e}")
            # Fallback to tile config if MCP config fails
            try:
                from app.agents.config.permissions import get_default_mcp_servers
                known_servers = get_default_mcp_servers()
                return server_name in known_servers
            except Exception as tile_error:
                logger.warning(f"Tile config fallback also failed: {tile_error}")
                # If all config fails, assume it's available to avoid blocking
                return True

    @staticmethod
    def get_server_name_for_mcp(server_name: str) -> str | None:
        """
        Get the server name for a given server name (identity function for compatibility).

        This function is kept for backward compatibility but is now essentially a pass-through
        since the frontend sends actual server names directly.

        Args:
            server_name: The MCP server name

        Returns:
            The same server name (for compatibility with existing code)
        """
        # Validate that it's a known server using centralized config
        try:
            mcp_config = get_mcp_config()
            if mcp_config.is_valid_server(server_name):
                return server_name
            logger.warning(f"Unknown MCP server name: {server_name}")
            return None
        except Exception as e:
            logger.warning(f"Error validating server name via MCP config: {e}")
            # Return the name as-is if validation fails to avoid breaking functionality
            return server_name

    @staticmethod
    def log_connection_summary(
        enabled_mcps: list[str],
        enabled_mcp_servers: list[str],
        connection_results: dict[str, str],
        all_server_configs: dict[str, dict],
        successful_connections_count: int
    ) -> None:
        """
        Log a comprehensive summary of MCP connection attempts.

        Args:
            enabled_mcps: Original list of enabled MCP IDs from sidebar
            enabled_mcp_servers: List of enabled MCP server names
            connection_results: Dictionary mapping server names to connection results
            all_server_configs: Dictionary of all possible server configurations
            successful_connections_count: Number of successful connections
        """
        # Summary logging removed - minimal logging for production
