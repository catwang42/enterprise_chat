"""
MCP Permission Service

This service handles permission-based access control for MCP servers.
It provides role-based filtering and access checking for MCP server operations.

Key Features:
- Role-based access control for MCP servers
- Permission checking based on user groups and agent configurations
- Integration with existing RBAC system from tile_config
"""

import logging
from typing import Optional

from fastapi import Request

from app.services.agent_service import agent_service
from app.agents.config.permissions import (
    DEFAULT_JWT_GROUPS_FIELDS,
    FALLBACK_MCP_SERVERS,
    can_edit_agent,
)
from app.utils.jwt_utils import get_username_from_request as jwt_get_username

logger = logging.getLogger(__name__)


class MCPPermissionService:
    """
    Service for handling MCP server permission checks and filtering.
    
    PERMISSION MODEL:
    - USAGE ACCESS: ALL users and service accounts can access ALL MCP servers for usage
    - ADMIN ACCESS: Only users with specific OIDC groups can edit/configure/lock agent settings
    
    Role permissions (TILE_ADMIN_ROLES) control admin access only, not usage access.
    """

    @staticmethod
    def get_username_from_request(request: Request) -> str:
        """Extract username from request cookies or headers using the JWT utility."""
        username = jwt_get_username(request)
        msg = f"MCP Permission: Username from JWT utils: '{username}'"
        logger.info(msg)
        return username

    @staticmethod
    async def extract_groups_from_request(request: Request) -> list[str]:
        """Extract groups/roles from session-based authentication. Returns list of groups."""
        # Try to get session ID from cookies
        session_id = request.cookies.get("auth-session")
        msg = f"MCP Permission: Session ID from cookies: {session_id}"
        logger.info(msg)

        if not session_id:
            # Fallback for development/testing
            groups_header = request.headers.get("X-Groups", "")
            msg = f"MCP Permission: No session ID, using X-Groups header: '{groups_header}'"
            logger.info(msg)
            return groups_header.split(",") if groups_header else []

        try:
            # Import here to avoid circular imports
            from app.routes.oidc import oidc_auth_manager
            from app.utils.jwt_utils import safe_get_session_token

            # Get JWT token from Redis session store with retry logic
            id_token = safe_get_session_token(session_id, "id_token", max_retries=3)
            msg = f"MCP Permission: JWT token from session {session_id}: {'Found' if id_token else 'Not found'}"
            logger.info(msg)

            if not id_token:
                msg = f"No JWT token found in session {session_id} after retries"
                logger.warning(msg)
                return []

            # Verify and decode the JWT token with JWK rotation fallback
            from app.utils.jwt_utils import verify_token_with_jwk_fallback
            decoded_claims = await verify_token_with_jwk_fallback(id_token)
            msg = f"MCP Permission: Decoded JWT claims keys: {list(decoded_claims.keys())}"
            # logger.info(msg)

            # Extract groups/roles from verified JWT
            groups = []
            for groups_field in DEFAULT_JWT_GROUPS_FIELDS:
                groups_data = decoded_claims.get(groups_field, [])
                if groups_data:
                    if isinstance(groups_data, list):
                        groups.extend(groups_data)
                    elif isinstance(groups_data, str):
                        groups.append(groups_data)
                    msg = f"MCP Permission: Extracted groups {groups} from JWT field '{groups_field}'"
                    # logger.info(msg)
                    break

            return groups

        except Exception as e:
            msg = f"Error extracting groups from session: {e}"
            logger.error(msg, exc_info=True)
            return []

    @staticmethod
    async def extract_user_info_from_request(request: Request) -> tuple[str, list[str]]:
        """Extract username and groups/roles from request. Returns (username, groups)"""
        username = MCPPermissionService.get_username_from_request(request)
        groups = await MCPPermissionService.extract_groups_from_request(request)
        return (username, groups)

    @staticmethod
    def get_accessible_mcp_servers_for_user(groups: list[str]) -> set[str]:
        """
        Get the set of MCP server names that the user can access for usage.

        ALL USERS can access ALL MCP servers for usage. Role permissions only control
        admin/configuration access, not usage access.

        Args:
            groups: List of OIDC groups/roles (for logging/audit purposes)

        Returns:
            Set of all available MCP server names (full access for all users)
        """
        # All users and service accounts can access all MCP servers for usage
        try:
            from app.agents.config.mcp_config import get_mcp_config
            mcp_config = get_mcp_config()
            all_servers = set(mcp_config.get_server_ids())
            msg = f"User with groups {groups} granted access to all {len(all_servers)} MCP servers for usage"
            logger.debug(msg)
            return all_servers
        except Exception as e:
            msg = f"Error getting MCP servers from config, using fallback: {e}"
            logger.warning(msg)
            # Use fallback servers if config loading fails
            fallback_servers = set(FALLBACK_MCP_SERVERS)
            msg = f"User with groups {groups} granted access to fallback {len(fallback_servers)} MCP servers"
            logger.debug(msg)
            return fallback_servers

    @staticmethod
    def can_access_mcp_server(groups: list[str], server_name: str) -> bool:
        """
        Check if the given groups have permission to access a specific MCP server for usage.

        ALL USERS can access ALL MCP servers for usage. This always returns True.

        Args:
            groups: List of OIDC groups/roles (for logging/audit purposes)
            server_name: The MCP server name to check

        Returns:
            Always True - all users can access all MCP servers for usage
        """
        accessible_servers = MCPPermissionService.get_accessible_mcp_servers_for_user(groups)
        return server_name in accessible_servers

    @staticmethod
    def filter_mcp_servers_by_permissions(
        requested_servers: list[str],
        groups: list[str]
    ) -> tuple[list[str], list[str]]:
        """
        Filter MCP servers based on user permissions for usage.

        ALL USERS can access ALL MCP servers for usage.

        Args:
            requested_servers: List of MCP server names requested by user
            groups: List of OIDC groups/roles (for logging/audit purposes)

        Returns:
            Tuple of (allowed_servers, denied_servers) - denied_servers is always empty
        """
        # All users can access all requested servers for usage
        allowed_servers = requested_servers.copy()
        denied_servers = []  # No servers are denied for usage

        msg = f"User with groups {groups} granted access to all {len(allowed_servers)} requested MCP servers"
        logger.debug(msg)

        return allowed_servers, denied_servers

    @staticmethod
    def get_server_permissions_mapping(groups: list[str]) -> dict[str, bool]:
        """
        Get a mapping of all available MCP servers to their permission status for usage.

        ALL USERS can access ALL MCP servers for usage, so all servers return True.

        Args:
            groups: List of OIDC groups/roles (for logging/audit purposes)

        Returns:
            Dictionary mapping server names to True (all servers accessible for usage)
        """
        # Get all available MCP servers
        try:
            from app.agents.config.mcp_config import get_mcp_config
            mcp_config = get_mcp_config()
            all_servers = list(mcp_config.get_server_ids())
        except Exception as e:
            msg = f"Error getting all server names from MCP config: {e}"
            logger.warning(msg)
            all_servers = FALLBACK_MCP_SERVERS  # Use configured fallback from tile_config

        # Check permissions for each server
        accessible_servers = MCPPermissionService.get_accessible_mcp_servers_for_user(groups)
        return {
            server: server in accessible_servers
            for server in all_servers
        }

    @staticmethod
    def log_permission_check(username: str, groups: list[str], requested_servers: list[str], allowed_servers: list[str], denied_servers: list[str]) -> None:
        """
        Log permission check results for auditing purposes.

        Args:
            username: Username making the request
            groups: User's groups/roles
            requested_servers: Servers that were requested
            allowed_servers: Servers that were allowed
            denied_servers: Servers that were denied
        """
        msg = f"MCP Permission Check - User: '{username}', Groups: {groups}"
        logger.info(msg)
        msg = f"  Requested: {requested_servers}"
        logger.info(msg)
        msg = f"  Allowed: {allowed_servers}"
        logger.info(msg)
        if denied_servers:
            msg = f"  Denied: {denied_servers}"
            logger.warning(msg)
        msg = f"  Result: {len(allowed_servers)}/{len(requested_servers)} servers granted"
        logger.info(msg)

    # ============== SELECTION AND LOCK METHODS ==============

    @staticmethod
    def can_change_mcp_for_agent(username: str, groups: list[str], agent_name: str) -> bool:
        """Check if user can change MCP configuration for specific agent based on roles/groups.

        For insights_data_agent: MCP config is system-controlled, no user can change.
        For user-specific agents (like Insights Lab): All users can lock/unlock their own configs.
        For other agents: Admin permissions required.
        """
        # Special case: insights_data_agent MCP is always system-controlled
        if agent_name == "insights_data_agent":
            msg = f"User '{username}' denied MCP configuration access to '{agent_name}' - MCP is system-controlled"
            logger.info(msg)
            return False

        # For user-specific agents (like Insights Lab), all users can lock their own configs
        if agent_service.is_user_specific(agent_name):
            msg = f"User '{username}' granted MCP configuration access to user-specific agent '{agent_name}'"
            logger.info(msg)
            return True

        # For other agents, check admin permissions
        result = can_edit_agent(groups, agent_name)

        if result:
            msg = f"User '{username}' granted MCP configuration access to '{agent_name}'"
            logger.info(msg)
        else:
            msg = f"User '{username}' with groups {groups} denied MCP configuration access to '{agent_name}'"
            logger.info(msg)

        return result

    @staticmethod
    def get_locked_mcp_configuration_for_agent(session, agent_name: str, username: str = None):
        """Get locked MCP configuration for a specific agent from database. For user-specific agents, username is required."""
        from app.agents.mcp_selector import MCPConfiguration
        from app.storage.agent_mcp_repository import AgentMCPRepository

        try:
            mcp_repo = AgentMCPRepository(session)
            mcp_config = mcp_repo.get_configuration(agent_name, username)
            # Only return if configuration exists AND is locked
            if mcp_config and mcp_config.is_locked:
                return MCPConfiguration(
                    agent_name=mcp_config.agent_name,
                    mcp_servers=mcp_config.mcp_servers,
                    mcp_ranking=mcp_config.mcp_ranking,
                    tool_selections=mcp_config.tool_selections,
                    tool_ranking=mcp_config.tool_ranking,
                    locked_by=mcp_config.locked_by,
                    locked_at=mcp_config.locked_at.isoformat(),
                    mcp_servers_default=mcp_config.mcp_servers_default,
                    mcp_ranking_default=mcp_config.mcp_ranking_default,
                    tool_selections_default=mcp_config.tool_selections_default
                )
            return None
        except Exception as e:
            msg = f"Error fetching locked MCP configuration for '{agent_name}': {e}"
            logger.exception(msg)
            return None

    def get_enabled_mcp_servers_with_permissions(
        self,
        enabled_mcps: Optional[list[str]] = None,
        agent_type=None,
        mcp_ranking: Optional[list[dict]] = None,
        tool_selections: Optional[dict[str, list[str]]] = None,
        user_groups: Optional[list[str]] = None,
        session=None,
        username: str = None
    ) -> tuple[list[str], list[str]]:
        """
        Get the list of MCP server names to connect to, filtered by user permissions and locks.

        Args:
            enabled_mcps: List of enabled MCP server names from the sidebar
            agent_type: The AgentType enum to use for default configuration
            mcp_ranking: Ranking information for enabled MCPs
            tool_selections: Optional dictionary mapping server names to lists of selected tool names
            user_groups: List of user groups for permission checking
            session: Database session to check for locked configurations
            username: Username for user-specific configurations

        Returns:
            Tuple of (allowed_servers, denied_servers)
        """
        # Check for locked configuration first if we have agent_type and session
        if agent_type and session:
            try:
                from app.storage.agent_mcp_repository import AgentMCPRepository

                agent_name = agent_type.get_agent_name() if hasattr(agent_type, 'get_agent_name') else str(agent_type)
                mcp_repo = AgentMCPRepository(session)
                locked_servers = mcp_repo.get_locked_mcp_servers_for_agent(agent_name, username)

                if locked_servers is not None:
                    logger.info(f"🔒 Using locked MCP configuration for {agent_name}: {locked_servers}")

                    # Still apply permission filtering to locked servers
                    if user_groups is not None:
                        allowed_servers, denied_servers = self.filter_mcp_servers_by_permissions(locked_servers, user_groups)
                        if denied_servers:
                            logger.warning(f"User denied access to locked MCP servers: {denied_servers}")
                        return allowed_servers, denied_servers
                    # Return locked servers without permission filtering (backward compatibility)
                    return locked_servers, []
            except Exception as e:
                logger.error(f"Error checking for MCP configuration: {e}")
                # Continue with normal flow if lock check fails

        # Get the original enabled servers (without permission filtering)
        from app.agents.services.mcp_connection_service import MCPConnectionService
        original_enabled_servers = MCPConnectionService.get_enabled_mcp_servers(enabled_mcps, agent_type, mcp_ranking, tool_selections)

        # If no user groups provided, return all servers (backward compatibility)
        if user_groups is None:
            logger.warning("No user groups provided for MCP permission checking - allowing all servers")
            return original_enabled_servers, []

        # Filter servers by permissions using the service
        allowed_servers, denied_servers = self.filter_mcp_servers_by_permissions(original_enabled_servers, user_groups)

        if denied_servers:
            logger.warning(f"User denied access to MCP servers: {denied_servers}")

        logger.info(f"📋 Enabled MCP servers after permission filtering: {allowed_servers}")
        return allowed_servers, denied_servers

    def get_effective_mcp_configuration_with_permissions(
        self,
        enabled_mcps: Optional[list[str]] = None,
        agent_type=None,
        mcp_ranking: Optional[list[dict]] = None,
        tool_selections: Optional[dict[str, list[str]]] = None,
        user_groups: Optional[list[str]] = None,
        session=None
    ) -> dict:
        """
        Get the effective MCP configuration (servers, ranking, tools) with permission filtering.

        This function checks for locked configurations and returns the complete MCP setup
        that should be used, including ranking and tool selections.

        Args:
            enabled_mcps: List of enabled MCP server names from the sidebar
            agent_type: The AgentType enum to use for default configuration
            mcp_ranking: Ranking information for enabled MCPs
            tool_selections: Optional dictionary mapping server names to lists of selected tool names
            user_groups: List of user groups for permission checking
            session: Database session to check for locked configurations

        Returns:
            Dict with 'servers', 'ranking', 'tool_selections', 'is_locked', 'denied_servers'
        """
        result = {
            "servers": [],
            "ranking": None,
            "tool_selections": None,
            "tool_ranking": None,
            "is_locked": False,
            "denied_servers": [],
            "locked_by": None,
            "locked_at": None
        }

        # Check for any configuration (locked or unlocked) first if we have agent_type and session
        if agent_type and session:
            try:
                from app.storage.agent_mcp_repository import AgentMCPRepository

                agent_name = agent_type.get_agent_name() if hasattr(agent_type, 'get_agent_name') else str(agent_type)
                mcp_repo = AgentMCPRepository(session)
                db_config = mcp_repo.get_complete_configuration_for_agent(agent_name)

                if db_config:
                    config_status = "locked" if db_config["is_locked"] else "unlocked"
                    logger.info(f"🔒 Using complete {config_status} MCP configuration for {agent_name}")

                    # Use database configuration (locked or unlocked)
                    db_servers = db_config["mcp_servers"]
                    result["ranking"] = db_config["mcp_ranking"]
                    result["tool_selections"] = db_config["tool_selections"]
                    result["tool_ranking"] = db_config["tool_ranking"]
                    result["is_locked"] = db_config["is_locked"]
                    result["locked_by"] = db_config["locked_by"]
                    result["locked_at"] = db_config["locked_at"]

                    # Still apply permission filtering to database servers
                    if user_groups is not None:
                        allowed_servers, denied_servers = self.filter_mcp_servers_by_permissions(db_servers, user_groups)
                        result["servers"] = allowed_servers
                        result["denied_servers"] = denied_servers
                        if denied_servers:
                            config_type = "locked" if db_config["is_locked"] else "unlocked"
                            logger.warning(f"User denied access to {config_type} MCP servers: {denied_servers}")
                    else:
                        # Return database servers without permission filtering (backward compatibility)
                        result["servers"] = db_servers

                    return result

            except Exception as e:
                logger.error(f"Error checking for MCP configuration: {e}")
                # Continue with normal flow if lock check fails

        # No locked configuration - use provided parameters
        from app.agents.services.mcp_connection_service import MCPConnectionService
        original_enabled_servers = MCPConnectionService.get_enabled_mcp_servers(enabled_mcps, agent_type, mcp_ranking, tool_selections)
        result["ranking"] = mcp_ranking
        result["tool_selections"] = tool_selections

        # Apply permission filtering
        if user_groups is not None:
            allowed_servers, denied_servers = self.filter_mcp_servers_by_permissions(original_enabled_servers, user_groups)
            result["servers"] = allowed_servers
            result["denied_servers"] = denied_servers
            if denied_servers:
                logger.warning(f"User denied access to MCP servers: {denied_servers}")
        else:
            logger.warning("⚠️ FALLBACK: No user groups provided for MCP permission checking - allowing all servers")
            result["servers"] = original_enabled_servers

        logger.info(f"📋 Effective MCP configuration: {len(result['servers'])} servers, locked={result['is_locked']}")
        return result

    def create_all_server_configs_with_permissions(
        self,
        user_groups: list[str],
        midas_token: Optional[str] = None,
        hubble_token: Optional[str] = None,
        superset_token: Optional[str] = None,
        glean_token: Optional[str] = None,
        pdw_redshift_token: Optional[str] = None
    ) -> dict[str, dict]:
        """
        Create configuration for MCP servers that the user has permission to access.

        Args:
            user_groups: List of OIDC groups/roles for permission checking
            midas_token: Authentication token for Midas MCP server
            hubble_token: Authentication token for Hubble MCP server
            superset_token: Authentication token for Superset MCP server
            glean_token: Authentication token for Glean MCP server
            pdw_redshift_token: Authentication token for PDW Redshift MCP server

        Returns:
            Dictionary mapping server names to their configurations (filtered by permissions)
        """
        from app.agents.services.mcp_connection_service import MCPConnectionService

        # Get all possible server configs
        all_server_configs = MCPConnectionService.create_all_server_configs(midas_token, hubble_token, superset_token, glean_token, pdw_redshift_token)

        # Get servers the user can access
        accessible_servers = self.get_accessible_mcp_servers_for_user(user_groups)

        # Filter to only include accessible servers
        filtered_configs = {
            server_name: config
            for server_name, config in all_server_configs.items()
            if server_name in accessible_servers
        }

        # Log which servers were filtered out
        filtered_out = set(all_server_configs.keys()) - set(filtered_configs.keys())
        if filtered_out:
            logger.info(f"Filtered out MCP servers due to permissions: {filtered_out}")

        msg = f"User with groups {user_groups} can access server configs: {list(filtered_configs.keys())}"
        # logger.info(msg)
        return filtered_configs
