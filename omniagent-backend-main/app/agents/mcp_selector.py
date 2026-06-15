"""
MCP Selection Module (Refactored)

This module handles the logic for selecting and configuring MCP servers
based on user selections from the right sidebar.

Refactored to use service layer for better separation of concerns and
to eliminate circular dependencies.

Enhanced with permission-based controls for MCP server access.

Key Features:
- Role-based access control for MCP servers
- Permission-aware server selection and configuration
- API endpoints for MCP permissions and availability checking
- Backward compatibility with existing code

Usage:
    # Import the router and include it in your FastAPI app
    from app.agents.mcp_selector import mcp_router
    app.include_router(mcp_router, prefix="/api")

    # Use permission-aware functions
    allowed_servers, denied = get_enabled_mcp_servers_with_permissions(
        enabled_mcps=["grab-data", "midas"],
        user_groups=["ti-plf-analytics-portal-superadmin"]
    )
"""
import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.services.mcp_auth_service import MCPAuthService
from app.agents.services.mcp_connection_service import MCPConnectionService
from app.agents.services.mcp_instruction_service import MCPInstructionService
from app.agents.services.mcp_permission_service import MCPPermissionService
from app.agents.services.mcp_tool_service import MCPToolService
from app.services.agent_service import agent_service
from app.storage.agent_mcp_repository import AgentMCPRepository
from app.storage.connection import get_session
from app.utils.permissions import check_agent_edit_permissions, validate_agent_name

# Import config modules that are used frequently (safe - no circular imports)
try:
    from app.agents.config.permissions import get_default_mcp_servers
except ImportError:
    # Graceful fallback if tile_config is not available
    def get_default_mcp_servers() -> list[str]:
        return []

logger = logging.getLogger(__name__)

# Create FastAPI router for MCP operations
mcp_router = APIRouter(prefix="/mcp", tags=["mcp"])


# Pydantic models for API responses
class MCPPermission(BaseModel):
    """MCP access permission response."""
    can_access_servers: dict[str, bool]
    available_servers: list[str]
    username: str


class MCPServerStatus(BaseModel):
    """MCP server status response."""
    server_name: str
    available: bool
    error_message: str | None = None
    tools: list[dict] | None = None


class MCPConfiguration(BaseModel):
    """MCP configuration for an agent.

    Tool Selection Semantics:
    - null/omitted: All tools enabled (backward compatibility)
    - {}: Same as null - all tools enabled
    - {"server": null}: All tools from server (couldn't authenticate to fetch list)
    - {"server": []}: Server enabled but all tools explicitly disabled
    - {"server": ["t1", "t2"]}: Only specified tools from that server
    """
    agent_name: str
    mcp_servers: list[str] = Field(..., description="List of enabled MCP server IDs")
    mcp_ranking: list[dict] | None = Field(
        None,
        description="Server priority ranking as list of {id, rank} objects (1 = highest priority)"
    )
    tool_selections: dict[str, list[str] | None] | None = Field(
        None,
        description=(
            "Tool selection per server. Null = all tools; {} = all tools; "
            "{'server': null} = all tools from server; {'server': []} = no tools; "
            "{'server': ['t1']} = only specified tools"
        )
    )
    tool_ranking: dict[str, list[dict]] | None = Field(
        None, description="Tool priority ranking per server"
    )
    locked_by: str | None = Field(
        None, description="Username who locked this config (null = unlocked)"
    )
    locked_at: str | None = Field(
        None, description="ISO timestamp when locked (null = unlocked)"
    )
    available_servers: list[str] | None = Field(
        None, description="All selectable MCP servers from YAML config"
    )
    mcp_servers_default: list[str] = Field(
        None, description="Default enabled servers for reset"
    )
    mcp_ranking_default: list[dict] | None = Field(
        None, description="Default server ranking for reset"
    )
    tool_selections_default: dict[str, list[str] | None] | None = Field(
        None, description="Default tool selection for reset (same semantics as tool_selections)"
    )


class SetMCPConfigurationRequest(BaseModel):
    """Request to set MCP configuration for an agent.

    Tool Selection Semantics:
    - null/omitted: All tools enabled (backward compatibility)
    - {}: Same as null - all tools enabled
    - {"server": null}: All tools from server (couldn't authenticate to fetch list)
    - {"server": []}: Server enabled but all tools explicitly disabled
    - {"server": ["t1", "t2"]}: Only specified tools from that server
    """
    mcp_servers: list[str] = Field(..., description="List of MCP server IDs to enable")
    mcp_ranking: list[dict] | None = Field(
        None, description="Server priority ranking as list of {id, rank} objects"
    )
    tool_selections: dict[str, list[str] | None] | None = Field(
        None,
        description=(
            "Tool selection per server. Null = all tools; {} = all tools; "
            "{'server': null} = all tools from server; {'server': []} = no tools"
        )
    )
    tool_ranking: dict[str, list[dict]] | None = Field(
        None, description="Tool priority ranking per server"
    )
    is_admin_config: bool = Field(
        False,
        description=(
            "If true, save as base/admin config (no username suffix). "
            "Used by admin panel to set available servers for all users."
        )
    )


class MCPConfigurationResponse(BaseModel):
    """Response for MCP configuration operations."""
    success: bool
    message: str
    configuration: MCPConfiguration | None = None


class MCPSelectionPermission(BaseModel):
    """MCP selection permission response."""
    can_change_mcp: bool
    username: str
    locked_configuration: MCPConfiguration | None = None

# Initialize services
_auth_service = MCPAuthService()
_connection_service = MCPConnectionService()
_instruction_service = MCPInstructionService()
_permission_service = MCPPermissionService()
_tool_service = MCPToolService()


# ============== PERMISSION-AWARE HELPER FUNCTIONS ==============

async def get_current_user_info(request: Request) -> tuple[str, list[str]]:
    """Dependency to get current username and groups."""
    return await _permission_service.extract_user_info_from_request(request)


# REMOVED: Problematic get_db_session function that bypasses cleanup
# Use Depends(get_session) directly for proper resource management


def can_change_mcp_for_agent(username: str, groups: list[str], agent_name: str) -> bool:
    """Check if user can change MCP configuration for specific agent based on roles/groups."""
    return _permission_service.can_change_mcp_for_agent(username, groups, agent_name)


def get_locked_mcp_configuration_for_agent(session: Session, agent_name: str, username: str = None) -> MCPConfiguration | None:
    """Get locked MCP configuration for a specific agent from database. For user-specific agents, username is required."""
    return _permission_service.get_locked_mcp_configuration_for_agent(session, agent_name, username)

def get_fallback_default_mcps() -> list[str]:
    """
    Get fallback default MCP server names using the MCP configuration.

    Returns:
        List of MCP server names that should be enabled by default as fallback
    """
    from app.agents.services.mcp_connection_service import MCPConnectionService
    return MCPConnectionService.get_fallback_default_mcps()


def get_default_mcps_for_agent_type(agent_type) -> list[str]:
    """
    Get the default MCP server names that should be enabled for a specific agent type.

    Args:
        agent_type: The AgentType enum value

    Returns:
        List of MCP server names that should be enabled by default for this agent type
    """
    from app.agents.services.mcp_connection_service import MCPConnectionService
    return MCPConnectionService.get_default_mcps_for_agent_type(agent_type)


def get_enabled_mcp_servers(enabled_mcps: list[str] | None = None, agent_type=None, mcp_ranking: list[dict] | None = None, tool_selections: dict[str, list[str]] | None = None) -> list[str]:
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
    from app.agents.services.mcp_connection_service import MCPConnectionService
    return MCPConnectionService.get_enabled_mcp_servers(enabled_mcps, agent_type, mcp_ranking, tool_selections)


# Delegate tool filtering to service
def filter_tools_by_user_selection(
    tools: list,
    server_name: str,
    tool_selections: dict[str, list[str]] | None = None
) -> list:
    """
    Filter tools based on user's tool selections for a specific server.

    This function delegates to the MCPToolService.
    """
    return _tool_service.filter_tools_by_user_selection(tools, server_name, tool_selections)


def create_tool_selections(selections: dict[str, list[str]]) -> dict[str, list[str]]:
    """
    Helper function to create tool selections dictionary with validation.

    This function delegates to the MCPToolService.
    """
    return _tool_service.validate_tool_selections(selections)


def create_all_server_configs(midas_token: str | None = None, hubble_token: str | None = None, superset_token: str | None = None, glean_token: str | None = None, pdw_redshift_token: str | None = None, atlassian_token: str | None = None, slack_token: str | None = None, gitlab_mcp_token: str | None = None, ring_token: str | None = None, gws_token: str | None = None) -> dict[str, dict]:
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
    from app.agents.services.mcp_connection_service import MCPConnectionService
    return MCPConnectionService.create_all_server_configs(midas_token, hubble_token, superset_token, glean_token, pdw_redshift_token, atlassian_token, slack_token, gitlab_mcp_token, ring_token, gws_token)


def filter_server_configs(all_server_configs: dict[str, dict], enabled_mcp_servers: list[str]) -> dict[str, dict]:
    """
    Filter server configurations to only include enabled ones.

    Args:
        all_server_configs: Dictionary of all possible server configurations
        enabled_mcp_servers: List of enabled MCP server names

    Returns:
        Filtered dictionary containing only enabled server configurations
    """
    from app.agents.services.mcp_connection_service import MCPConnectionService
    return MCPConnectionService.filter_server_configs(all_server_configs, enabled_mcp_servers)


def log_token_status(enabled_mcp_servers: list[str], midas_token: str | None = None, hubble_token: str | None = None, superset_token: str | None = None, glean_token: str | None = None, pdw_redshift_token: str | None = None, atlassian_token: str | None = None, slack_token: str | None = None, ring_token: str | None = None, gitlab_mcp_token: str | None = None, gws_token: str | None = None) -> None:
    """
    Log the authentication token status for enabled MCP servers.

    This function delegates to the MCPAuthService.
    """
    tokens = {
        "midas": midas_token,
        "hubble": hubble_token,
        "superset": superset_token,
        "glean": glean_token,
        "grab-data": None,
        "medallion": None,
        "pdw-redshift": pdw_redshift_token,
        "atlassian": atlassian_token,
        "slack-mcp": slack_token,
        "ring": ring_token,
        "gitlab-mcp": gitlab_mcp_token,
        "corp-gws-mcp": gws_token,
    }
    _auth_service.log_token_status(enabled_mcp_servers, tokens)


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
    from app.agents.services.mcp_connection_service import MCPConnectionService
    MCPConnectionService.log_connection_summary(
        enabled_mcps, enabled_mcp_servers, connection_results, all_server_configs, successful_connections_count
    )


def get_default_enabled_mcps(agent_type=None) -> list[str]:
    """
    Get the default list of enabled MCP server names.

    Args:
        agent_type: The AgentType enum to use for defaults. If None, uses fallback defaults.

    Returns:
        List of default enabled MCP server names
    """
    from app.agents.services.mcp_connection_service import MCPConnectionService
    return MCPConnectionService.get_default_enabled_mcps(agent_type)


def is_mcp_server_available(server_name: str) -> bool:
    """
    Check if a server name corresponds to an available MCP server.

    Args:
        server_name: The MCP server name

    Returns:
        True if the server name is in the known list of MCP servers, False otherwise
    """
    from app.agents.services.mcp_connection_service import MCPConnectionService
    return MCPConnectionService.is_mcp_server_available(server_name)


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
    from app.agents.services.mcp_connection_service import MCPConnectionService
    return MCPConnectionService.get_server_name_for_mcp(server_name)


# Delegate to tool service
def _format_tool_info(tools: list) -> list:
    """
    Helper function to format tool information for API responses.

    This function delegates to the MCPToolService.
    """
    return _tool_service.format_tools_for_api(tools)


# ============== PERMISSION-AWARE FUNCTIONS ==============

def get_enabled_mcp_servers_with_permissions(
    enabled_mcps: list[str] | None = None,
    agent_type=None,
    mcp_ranking: list[dict] | None = None,
    tool_selections: dict[str, list[str]] | None = None,
    user_groups: list[str] | None = None,
    session: Session | None = None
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

    Returns:
        Tuple of (allowed_servers, denied_servers)
    """
    return _permission_service.get_enabled_mcp_servers_with_permissions(
        enabled_mcps, agent_type, mcp_ranking, tool_selections, user_groups, session
    )


def get_effective_mcp_configuration_with_permissions(
    enabled_mcps: list[str] | None = None,
    agent_type=None,
    mcp_ranking: list[dict] | None = None,
    tool_selections: dict[str, list[str]] | None = None,
    user_groups: list[str] | None = None,
    session: Session | None = None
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
    return _permission_service.get_effective_mcp_configuration_with_permissions(
        enabled_mcps, agent_type, mcp_ranking, tool_selections, user_groups, session
    )


def create_all_server_configs_with_permissions(
    user_groups: list[str],
    midas_token: str | None = None,
    hubble_token: str | None = None,
    superset_token: str | None = None,
    glean_token: str | None = None,
    pdw_redshift_token: str | None = None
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
    return _permission_service.create_all_server_configs_with_permissions(
        user_groups, midas_token, hubble_token, superset_token, glean_token, pdw_redshift_token
    )


# ============== MCP CONFIGURATION LOCK API ENDPOINTS ==============

@mcp_router.get("/config/permissions/{agent_name}")
async def get_mcp_selection_permissions(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get user permissions for MCP selection for a specific agent."""
    logger.info(f"MCP selection permissions request for agent '{agent_name}'")

    # Validate agent name using centralized utility
    validate_agent_name(agent_name)

    username, groups = user_info

    # Check permissions - MCP uses same tile-level permissions as other configurations
    can_change = can_change_mcp_for_agent(username, groups, agent_name)
    # logger.info(f"MCP selection permission result for '{username}' on '{agent_name}': {can_change}")

    # Check for locked MCP configuration
    locked_configuration = get_locked_mcp_configuration_for_agent(session, agent_name, username)

    return MCPSelectionPermission(
        can_change_mcp=can_change,
        username=username,
        locked_configuration=locked_configuration
    )


@mcp_router.get("/config/{agent_name}")
async def get_mcp_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get locked MCP configuration for a specific agent."""
    validate_agent_name(agent_name)

    username, groups = user_info

    try:
        mcp_repo = AgentMCPRepository(session)
        mcp_config = mcp_repo.get_configuration(agent_name, username)

        if not mcp_config:
            raise HTTPException(status_code=404, detail=f"No MCP configuration found for agent '{agent_name}'")

        return MCPConfiguration(
            agent_name=mcp_config.agent_name,
            mcp_servers=mcp_config.mcp_servers,
            mcp_ranking=mcp_config.mcp_ranking,
            tool_selections=mcp_config.tool_selections,
            tool_ranking=mcp_config.tool_ranking,
            locked_by=mcp_config.locked_by,
            locked_at=mcp_config.locked_at.isoformat()
        )
    except Exception as e:
        logger.error(f"Error fetching MCP configuration for '{agent_name}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@mcp_router.post("/config/{agent_name}")
async def set_mcp_configuration(
    agent_name: str,
    request: SetMCPConfigurationRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Set (create or update) MCP configuration for a specific agent.

    For user-specific agents (like Insights Lab): Users can lock their own configs.
    For other agents: Admin permissions required.
    """
    # Validate agent name using centralized utility
    validate_agent_name(agent_name)

    username, groups = user_info

    is_user_specific_agent = agent_service.is_user_specific(agent_name)

    # Check permissions:
    # - Admin config (is_admin_config=True): always require admin permissions
    # - User-specific agents: all users can save their own configs
    # - Other agents: require admin permissions
    if request.is_admin_config or not is_user_specific_agent:
        check_agent_edit_permissions(username, groups, agent_name)

    # Validate that requested MCP servers are valid
    accessible_servers = _permission_service.get_accessible_mcp_servers_for_user(groups)
    invalid_servers = [server for server in request.mcp_servers if server not in accessible_servers]

    if invalid_servers:
        raise HTTPException(
            status_code=400,
            detail=f"User does not have access to MCP servers: {invalid_servers}"
        )

    # Validate tool selections if provided
    if request.tool_selections:
        # Check that tool selections only reference servers that are being enabled
        invalid_tool_servers = [server for server in request.tool_selections.keys() if server not in request.mcp_servers]
        if invalid_tool_servers:
            raise HTTPException(
                status_code=400,
                detail=f"Tool selections reference servers not in mcp_servers list: {invalid_tool_servers}"
            )

    # Validate MCP ranking if provided
    if request.mcp_ranking:
        # Check that ranking only references servers that are being enabled
        ranking_servers = [item.get("id", "") for item in request.mcp_ranking if isinstance(item, dict)]
        invalid_ranking_servers = [server for server in ranking_servers if server not in request.mcp_servers]
        if invalid_ranking_servers:
            raise HTTPException(
                status_code=400,
                detail=f"MCP ranking references servers not in mcp_servers list: {invalid_ranking_servers}"
            )

    # Validate tool ranking if provided
    if request.tool_ranking:
        # Check that tool ranking only references servers that are being enabled
        invalid_tool_ranking_servers = [server for server in request.tool_ranking.keys() if server not in request.mcp_servers]
        if invalid_tool_ranking_servers:
            raise HTTPException(
                status_code=400,
                detail=f"Tool ranking references servers not in mcp_servers list: {invalid_tool_ranking_servers}"
            )

    try:
        mcp_repo = AgentMCPRepository(session)

        # Admin panel (is_admin_config): save as base config (no username suffix)
        # User sidebar: save as user-specific config if agent supports it
        save_username = None if request.is_admin_config else (username if is_user_specific_agent else None)
        mcp_config = mcp_repo.upsert_configuration(
            agent_name=agent_name,
            mcp_servers=request.mcp_servers,
            mcp_ranking=request.mcp_ranking,
            tool_selections=request.tool_selections,
            tool_ranking=request.tool_ranking,
            locked_by=username,
            username=save_username
        )

        # For user-specific agents, the base configs should not be locked
        # TODO: Remove after fixes on Admin Panel updates that modifying the mcp config does not lock it
        if is_user_specific_agent and request.is_admin_config and mcp_config.is_locked:
            mcp_config.is_locked = False
            session.commit()

        # Repair mcp_servers_default if it was not populated (e.g. registry lookup failed at creation time)
        if not mcp_config.mcp_servers_default:
            from app.agents.config.permissions import (
                get_available_mcp_servers_for_agent_type,
            )
            # fallback_defaults = [s for s in get_available_mcp_servers_for_agent_type(agent_name) if s != "pdw-redshift"]
            fallback_defaults = list(get_available_mcp_servers_for_agent_type(agent_name))
            if fallback_defaults:
                mcp_config.mcp_servers_default = fallback_defaults
                session.commit()
                logger.info(f"Backfilled mcp_servers_default for '{agent_name}' (user: {username}) with {fallback_defaults}")

        return MCPConfigurationResponse(
            success=True,
            message=f"MCP configuration updated for agent '{agent_name}'",
            configuration=MCPConfiguration(
                agent_name=mcp_config.agent_name,
                mcp_servers=mcp_config.mcp_servers,
                mcp_ranking=mcp_config.mcp_ranking,
                tool_selections=mcp_config.tool_selections,
                tool_ranking=mcp_config.tool_ranking,
                locked_by=mcp_config.locked_by,
                locked_at=mcp_config.locked_at.isoformat()
            )
        )
    except Exception as e:
        logger.error(f"Error setting MCP configuration for '{agent_name}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@mcp_router.post("/config/{agent_name}/unlock")
async def unlock_mcp_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Unlock MCP configuration for a specific agent (sets is_locked=False but keeps config data).

    For user-specific agents (like Insights Lab): Users can unlock their own configs.
    For other agents: Admin permissions required.
    """
    # Validate agent name using centralized utility
    validate_agent_name(agent_name)

    username, groups = user_info

    try:
        mcp_repo = AgentMCPRepository(session)

        # Check if configuration exists (user-specific or admin)
        config = None
        is_user_specific_agent = agent_service.is_user_specific(agent_name)

        if is_user_specific_agent:
            # For user-specific agents, check user's own config
            config = mcp_repo.get_configuration(agent_name, username)
            if config and config.locked_by != username:
                # User trying to unlock someone else's config - not allowed
                raise HTTPException(
                    status_code=403,
                    detail=f"User '{username}' cannot unlock configuration locked by '{config.locked_by}'"
                )
        else:
            # For non-user-specific agents, require admin permissions
            check_agent_edit_permissions(username, groups, agent_name)
            config = mcp_repo.get_configuration(agent_name, None)

        if not config:
            # No config exists = already unlocked (no lock to remove)
            # Return a response that indicates unlocked state for frontend
            response = MCPConfigurationResponse(
                success=True,
                message=f"No MCP configuration found for agent '{agent_name}' - already unlocked (no lock exists)",
                configuration=MCPConfiguration(
                    agent_name=agent_name,
                    mcp_servers=[],  # Empty since no config exists
                    mcp_ranking=None,
                    tool_selections=None,
                    tool_ranking=None,
                    locked_by=None,  # None indicates no lock
                    locked_at=None
                )
            )
            return response

        # Check current lock status
        if not config.is_locked:
            # Already unlocked - this is not an error
            return MCPConfigurationResponse(
                success=True,
                message=f"MCP configuration for agent '{agent_name}' is already unlocked",
                configuration=MCPConfiguration(
                    agent_name=config.agent_name,
                    mcp_servers=config.mcp_servers,
                    mcp_ranking=config.mcp_ranking,
                    tool_selections=config.tool_selections,
                    tool_ranking=config.tool_ranking,
                    locked_by=None,  # None indicates unlocked
                    locked_at=None
                )
            )

        # Unlock the configuration (set is_locked to False)
        # Use the config object we already have instead of querying again
        try:
            config.is_locked = False
            config.updated_at = datetime.utcnow()
            session.commit()
            return MCPConfigurationResponse(
                success=True,
                message=f"MCP configuration unlocked for agent '{agent_name}' (lock removed, config data preserved)",
                configuration=MCPConfiguration(
                    agent_name=config.agent_name,
                    mcp_servers=config.mcp_servers,
                    mcp_ranking=config.mcp_ranking,
                    tool_selections=config.tool_selections,
                    tool_ranking=config.tool_ranking,
                    locked_by=None,  # Set to None after unlocking
                    locked_at=None  # Set to None after unlocking
                )
            )
        except Exception as e:
            session.rollback()
            logger.error(f"Error updating unlock status for '{agent_name}': {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Failed to unlock configuration: {e!s}")
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"Error unlocking MCP configuration for '{agent_name}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@mcp_router.delete("/config/{agent_name}")
async def delete_mcp_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Delete MCP configuration for a specific agent.

    For user-specific agents (like Insights Lab): Users can delete their own configs.
    For other agents: Admin permissions required.

    Note: This completely removes the configuration. To unlock but keep config, use POST /unlock instead.
    """
    validate_agent_name(agent_name)

    username, groups = user_info

    try:
        mcp_repo = AgentMCPRepository(session)
        is_user_specific_agent = agent_service.is_user_specific(agent_name)

        if is_user_specific_agent:
            # For user-specific agents, users can delete their own configs
            config = mcp_repo.get_configuration(agent_name, username)
            if config and config.locked_by != username:
                # User trying to delete someone else's config - not allowed
                raise HTTPException(
                    status_code=403,
                    detail=f"User '{username}' cannot delete configuration locked by '{config.locked_by}'"
                )
        # For non-user-specific agents, require admin permissions
        elif not can_change_mcp_for_agent(username, groups, agent_name):
            raise HTTPException(
                status_code=403,
                detail=f"User '{username}' does not have admin permission to configure MCP servers for '{agent_name}'"
            )

        deleted = mcp_repo.delete_configuration(agent_name, username if is_user_specific_agent else None)

        if not deleted:
            raise HTTPException(status_code=404, detail=f"No MCP configuration found for agent '{agent_name}'")

        return MCPConfigurationResponse(
            success=True,
            message=f"MCP configuration removed for agent '{agent_name}'"
        )
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"Error deleting MCP configuration for '{agent_name}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@mcp_router.get("/config")
async def list_all_mcp_configurations(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """List all MCP configurations. Admin only."""
    username, groups = user_info

    # Check if user has any admin permissions
    has_admin_permission = any(can_change_mcp_for_agent(username, groups, name) for name in agent_service.get_all_agent_names())

    if not has_admin_permission:
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have admin permissions"
        )

    try:
        mcp_repo = AgentMCPRepository(session)
        configurations = mcp_repo.list_all_configurations()

        return [
            MCPConfiguration(
                agent_name=config.agent_name,
                mcp_servers=config.mcp_servers,
                mcp_ranking=config.mcp_ranking,
                tool_selections=config.tool_selections,
                tool_ranking=config.tool_ranking,
                locked_by=config.locked_by,
                locked_at=config.locked_at.isoformat()
            )
            for config in configurations
        ]
    except Exception as e:
        logger.error(f"Error listing MCP configurations: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@mcp_router.get(
    "/effective-config/{agent_name}",
    summary="Get Effective MCP Configuration",
    description="""
Get the effective MCP configuration that would be used by an agent, including lock status.

**Priority order for configuration:**
1. User-specific config (for user-specific agents like Insights Lab)
2. Admin/global config (if exists in database)
3. Default config from YAML

**Null field handling:**
- `tool_selections`/`tool_selections_default`: Auto-populated from MCP servers (cached 1 hour)
- `mcp_ranking`/`mcp_ranking_default`: Auto-generated from server order (1-indexed)

**Tool Selection Value Semantics:**
| Value | Meaning |
|-------|---------|
| `null` (field omitted) | All tools enabled (backward compatibility) |
| `{}` (empty dict) | Same as null - all tools enabled |
| `{"server": null}` | All tools from server (couldn't authenticate to fetch list) |
| `{"server": []}` | Server enabled but all tools explicitly disabled |
| `{"server": ["t1", "t2"]}` | Only specified tools from that server |

**Response fields:**
- `mcp_servers`: Currently enabled MCP server IDs
- `available_servers`: All selectable servers from YAML config
- `tool_selections`: Current tool selection (null value = all tools)
- `tool_selections_default`: Default tool selection for reset
- `mcp_ranking`: Server priority ranking (1 = highest priority)
- `is_locked`: Whether config is locked by admin
- `user_can_change`: Whether current user can modify the config
"""
)
async def get_effective_mcp_configuration(
    agent_name: str,
    request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get the effective MCP configuration that would be used by an agent (including locks).

    Priority order:
    1. User-specific config (for user-specific agents like insights_generation)
    2. Admin config (if exists)
    3. Default config

    Null fields are automatically populated:
    - tool_selections/tool_selections_default: Fetched from MCP servers (cached 1 hour)
    - mcp_ranking/mcp_ranking_default: Generated from server order (1-indexed)

    Tool selection semantics:
    - null/omitted: All tools enabled (backward compatibility)
    - {}: Same as null - all tools enabled
    - {"server": null}: All tools from server (couldn't authenticate)
    - {"server": []}: Server enabled but all tools explicitly disabled
    - {"server": ["t1"]}: Only specified tools from that server
    """
    validate_agent_name(agent_name)

    username, groups = user_info
    session_id = request.cookies.get("auth-session")

    try:
        from app.agents.services.mcp_tool_service import (
            generate_ranking_from_servers,
            get_tools_for_servers,
        )
        from app.storage.agent_mcp_repository import AgentMCPRepository
        mcp_repo = AgentMCPRepository(session)

        # Always get MCP servers from YAML — YAML is the sole source of truth for defaults
        from app.agents.config.permissions import (
            get_available_mcp_servers_for_agent_type,
            get_enabled_mcp_servers_for_agent_type,
        )
        available_servers_yaml = list(get_available_mcp_servers_for_agent_type(agent_name))
        enabled_servers_yaml = list(get_enabled_mcp_servers_for_agent_type(agent_name))
        # Filter out pdw-redshift as it's handled separately
        # available_servers = [s for s in available_servers_yaml if s != "pdw-redshift"]
        # default_enabled_servers = [s for s in enabled_servers_yaml if s != "pdw-redshift"]
        available_servers = available_servers_yaml
        default_enabled_servers = enabled_servers_yaml

        # Helper function to enrich config with discovered tools and rankings
        async def enrich_mcp_config(
            mcp_servers: list[str],
            mcp_servers_default: list[str],
            tool_selections: dict | None,
            tool_selections_default: dict | None,
            mcp_ranking: list | None,
            mcp_ranking_default: list | None
        ) -> tuple[dict | None, dict | None, list | None, list | None]:
            """Enrich config by discovering available tools (cached) and filling defaults.

            Tool discovery and user preference are separate concerns:
            - tool_selections_default: always reflects what tools each MCP server actually has
              (fetched via Redis cache, 1-hour TTL)
            - tool_selections: user's preference for which tools to enable (null = all tools)
            """
            # Always discover available tools via Redis cache (fast if warm)
            # Combine server lists into a single fetch to avoid duplicate connections
            all_servers = list(set((mcp_servers or []) + (mcp_servers_default or [])))
            discovered_tools: dict = {}
            if all_servers:
                try:
                    discovered_tools = await get_tools_for_servers(all_servers, session_id) or {}
                except Exception as e:
                    logger.warning(f"Failed to fetch tools for enrichment: {e}")

            # tool_selections_default: what tools each default server actually has
            if discovered_tools and mcp_servers_default:
                tool_selections_default = {s: discovered_tools.get(s) for s in mcp_servers_default if s in discovered_tools}

            # tool_selections: user preference. If not set, default to all available tools
            if tool_selections is None and discovered_tools and mcp_servers:
                tool_selections = {s: discovered_tools.get(s) for s in mcp_servers if s in discovered_tools}

            # Populate mcp_ranking (1-indexed)
            if mcp_ranking is None:
                if mcp_ranking_default is not None:
                    mcp_ranking = mcp_ranking_default
                elif mcp_servers:
                    mcp_ranking = generate_ranking_from_servers(mcp_servers)

            # Populate mcp_ranking_default (1-indexed)
            if mcp_ranking_default is None and mcp_servers_default:
                mcp_ranking_default = generate_ranking_from_servers(mcp_servers_default)

            return tool_selections, tool_selections_default, mcp_ranking, mcp_ranking_default

        # Fetch base config (no username) to merge its servers into available/defaults
        # This ensures servers added by admin via the admin panel appear for all users
        base_config = mcp_repo.get_complete_configuration_for_agent(agent_name, None)
        if base_config:
            base_servers = base_config["mcp_servers"] or []
            if base_servers:
                available_servers = list(set(available_servers + base_servers))
                logger.info(f"📋 Effective-config: Merged base config servers into available_servers for '{agent_name}': {base_servers}")
        logger.debug(f"📋 Effective-config: base available_servers: {available_servers}")

        # Priority 1: Check for user-specific config first (for user-specific agents like Insights Lab)
        if agent_service.is_user_specific(agent_name):
            db_configuration = mcp_repo.get_complete_configuration_for_agent(agent_name, username)
            if db_configuration:
                # Return user-specific configuration
                # If unlocked, set locked_by and locked_at to None for consistency
                is_locked = db_configuration["is_locked"]
                locked_by_value = db_configuration["locked_by"] if is_locked else None
                logger.info(f"📋 Effective-config: User config found for '{agent_name}' (user: {username}), is_locked={is_locked}, available_servers={available_servers}")
                # Always use YAML available_mcp_servers as the default pool.
                # DB mcp_servers_default is a stale snapshot from lock time — ignore it.
                resolved_mcp_servers_default = available_servers

                # Enrich: pass None for default ranking/tool_selections so they're
                # generated dynamically from YAML-derived resolved_mcp_servers_default
                # instead of using stale DB snapshots.
                tool_selections, tool_selections_default, mcp_ranking, mcp_ranking_default = await enrich_mcp_config(
                    db_configuration["mcp_servers"],
                    resolved_mcp_servers_default,
                    db_configuration["tool_selections"],
                    None,  # Ignore DB tool_selections_default — derive from YAML pool
                    db_configuration["mcp_ranking"],
                    None   # Ignore DB mcp_ranking_default — derive from YAML pool
                )

                return {
                    "agent_name": agent_name,
                    "effective_mcp_configuration": {
                        "mcp_servers": db_configuration["mcp_servers"],
                        "mcp_ranking": mcp_ranking,
                        "tool_selections": tool_selections,
                        "tool_ranking": db_configuration["tool_ranking"],
                        "is_locked": is_locked,
                        "locked_by": locked_by_value,
                        "locked_at": db_configuration["locked_at"].isoformat() if (is_locked and db_configuration["locked_at"]) else None,
                        "available_servers": available_servers,
                        "mcp_servers_default": resolved_mcp_servers_default,
                        "mcp_ranking_default": mcp_ranking_default,
                        "tool_selections_default": tool_selections_default
                    },
                    "user_can_change": can_change_mcp_for_agent(username, groups, agent_name),
                    "message": f"Using {'locked' if is_locked else 'unlocked'} user MCP configuration"
                }
            logger.info(f"📋 Effective-config: No user config found for '{agent_name}' (user: {username}), returning defaults")
        logger.debug(f"📋 Effective-config: priority 1 available_servers: {available_servers}")

        # Priority 2: Check for admin/global config (no username)
        # Reuse base_config already fetched above (line 989) to avoid duplicate DB query
        db_configuration = base_config
        if db_configuration:
            # Return admin configuration
            # If unlocked, set locked_by and locked_at to None for consistency
            is_locked = db_configuration["is_locked"]
            locked_by_value = db_configuration["locked_by"] if is_locked else None
            # Always use YAML available_mcp_servers as the default pool.
            # DB mcp_servers_default is a stale snapshot from lock time — ignore it.
            resolved_mcp_servers_default = available_servers
            logger.info(f"📋 Effective-config: Admin config found for '{agent_name}', is_locked={is_locked}, available_servers={available_servers}")

            # Enrich: pass None for default ranking/tool_selections so they're
            # generated dynamically from YAML-derived resolved_mcp_servers_default
            tool_selections, tool_selections_default, mcp_ranking, mcp_ranking_default = await enrich_mcp_config(
                db_configuration["mcp_servers"],
                resolved_mcp_servers_default,
                db_configuration["tool_selections"],
                None,  # Ignore DB tool_selections_default — derive from YAML pool
                db_configuration["mcp_ranking"],
                None   # Ignore DB mcp_ranking_default — derive from YAML pool
            )

            return {
                "agent_name": agent_name,
                "effective_mcp_configuration": {
                    "mcp_servers": db_configuration["mcp_servers"],
                    "mcp_ranking": mcp_ranking,
                    "tool_selections": tool_selections,
                    "tool_ranking": db_configuration["tool_ranking"],
                    "is_locked": is_locked,
                    "locked_by": locked_by_value,
                    "locked_at": db_configuration["locked_at"].isoformat() if (is_locked and db_configuration["locked_at"]) else None,
                    "available_servers": available_servers,
                    "mcp_servers_default": resolved_mcp_servers_default,
                    "mcp_ranking_default": mcp_ranking_default,
                    "tool_selections_default": tool_selections_default
                },
                "user_can_change": can_change_mcp_for_agent(username, groups, agent_name),
                "message": f"Using {'locked' if is_locked else 'unlocked'} admin MCP configuration"
            }
        logger.debug(f"📋 Effective-config: priority 2 available_servers: {available_servers}")

        # Priority 3: No DB config, return defaults
        can_change = can_change_mcp_for_agent(username, groups, agent_name)

        # If user cannot change MCP, treat it as locked (system-controlled)
        is_locked_for_display = not can_change

        # Use YAML mcp_servers (already fetched above)
        default_mcp_servers = default_enabled_servers
        logger.debug(f"📋 Effective-config: priority 3 default_mcp_servers: {default_mcp_servers}")

        # For system-controlled agents (like insights_data_agent), MCPs should be deselected
        # Otherwise use the defaults from modular config
        enabled_mcp_servers = [] if is_locked_for_display else default_mcp_servers

        # Enrich null fields for default config
        tool_selections, tool_selections_default, mcp_ranking, mcp_ranking_default = await enrich_mcp_config(
            enabled_mcp_servers,
            available_servers,
            None,  # No tool_selections in default config
            None,  # No tool_selections_default in default config
            None,  # No mcp_ranking in default config
            None   # No mcp_ranking_default in default config
        )
        logger.debug(f"📋 Effective-config: enriched default_mcp_servers: {default_mcp_servers}")

        logger.info(f"📋 Effective-config: No config found for '{agent_name}' (user: {username}), is_locked={is_locked_for_display}, user_can_change={can_change}, available_servers={available_servers}")
        return {
            "agent_name": agent_name,
            "effective_mcp_configuration": {
                "is_locked": is_locked_for_display,
                "locked_by": None,
                "locked_at": None,
                "user_selectable": can_change,
                "available_servers": available_servers,
                "mcp_servers": enabled_mcp_servers,
                "mcp_ranking": mcp_ranking,
                "tool_selections": tool_selections,
                "tool_ranking": None,
                "mcp_servers_default": available_servers,
                "mcp_ranking_default": mcp_ranking_default,
                "tool_selections_default": tool_selections_default
            },
            "user_can_change": can_change,
            "message": "No MCP lock - user selection applies" if can_change else "MCP configuration is system-controlled"
        }

    except Exception as e:
        logger.error(f"Error getting effective MCP configuration for '{agent_name}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# ============== ORIGINAL MCP API ENDPOINTS ==============

@mcp_router.get("/permissions")
async def get_mcp_permissions(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> MCPPermission:
    """Get user permissions for MCP server access."""
    username, groups = user_info
    msg = f"MCP permissions request for user '{username}' with groups {groups}"
    # logger.info(msg)

    # Get server permissions mapping using the service
    server_permissions = _permission_service.get_server_permissions_mapping(groups)
    accessible_servers = _permission_service.get_accessible_mcp_servers_for_user(groups)

    return MCPPermission(
        can_access_servers=server_permissions,
        available_servers=list(accessible_servers),
        username=username
    )


@mcp_router.post("/check-availability")
async def check_mcp_servers_availability_with_permissions(
    server_names: list[str],
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session_id: str | None = None
) -> dict[str, MCPServerStatus]:
    """
    Check the availability of MCP servers, filtered by user permissions.

    Args:
        server_names: List of MCP server names to check
        user_info: Current user information from authentication

    Returns:
        Dictionary mapping server names to their status info
    """
    username, groups = user_info
    logger.info(f"MCP availability check request from user '{username}' for servers: {server_names}")

    # Filter servers by permissions using the service
    allowed_servers, denied_servers = _permission_service.filter_mcp_servers_by_permissions(server_names, groups)

    # Log permission check for auditing
    _permission_service.log_permission_check(username, groups, server_names, allowed_servers, denied_servers)

    # Check availability for allowed servers
    availability_results = {}

    if allowed_servers:
        raw_results = await check_mcp_servers_availability(allowed_servers, session_id)

        # Convert to MCPServerStatus objects
        for server_name, status in raw_results.items():
            availability_results[server_name] = MCPServerStatus(
                server_name=server_name,
                available=status["available"],
                error_message=status.get("error_message"),
                tools=status.get("tools")
            )

    # Add denied servers with permission error
    for server_name in denied_servers:
        availability_results[server_name] = MCPServerStatus(
            server_name=server_name,
            available=False,
            error_message=f"Access denied: User '{username}' does not have permission to access this MCP server"
        )

    logger.info(f"MCP availability check completed for user '{username}': {len(allowed_servers)} allowed, {len(denied_servers)} denied")
    return availability_results


# ============== ORIGINAL FUNCTIONS (PRESERVED FOR BACKWARD COMPATIBILITY) ==============

async def check_mcp_servers_availability(
    mcp_servers: list[str],
    session_id: str | None = None
) -> dict[str, dict]:
    """
    Check the availability of MCP servers by attempting to connect to each one.

    Enhanced to also return tool information including names, descriptions, and parameters.
    Uses service layer for authentication and connection management.

    Args:
        mcp_servers: List of MCP server names to check
        session_id: Session ID for JWT token extraction (if needed for auth)

    Returns:
        Dictionary mapping server names to their status info and tools
    """
    # Get authentication tokens for all servers
    tokens = await _auth_service.get_tokens_for_servers(mcp_servers, session_id)

    # Create server configurations
    all_server_configs = create_all_server_configs(
        midas_token=tokens.get("midas"),
        hubble_token=tokens.get("hubble"),
        superset_token=tokens.get("superset"),
        glean_token=tokens.get("glean"),
        pdw_redshift_token=tokens.get("pdw-redshift"),
        atlassian_token=tokens.get("atlassian"),
        slack_token=tokens.get("slack-mcp"),
        gitlab_mcp_token=tokens.get("gitlab-mcp"),
        ring_token=tokens.get("ring"),
        gws_token=tokens.get("corp-gws-mcp"),
    )

    # Filter to only requested servers
    server_configs = {
        name: config for name, config in all_server_configs.items()
        if name in mcp_servers
    }

    # Check each requested server using connection service (in parallel)
    import asyncio

    results = {}
    valid_servers = []

    for server_name in mcp_servers:
        if server_name not in server_configs:
            results[server_name] = {
                "available": False,
                "error_message": f"Unknown server: {server_name}",
                "tools": None
            }
        else:
            valid_servers.append(server_name)

    async def _check_server(server_name: str) -> tuple[str, dict]:
        server_config = server_configs[server_name]
        status = await _connection_service.test_server_connection(server_name, server_config)
        if status["available"]:
            formatted_tools = _tool_service.format_tools_for_api(status["tools"])
            return server_name, {"available": True, "error_message": None, "tools": formatted_tools}
        return server_name, {"available": False, "error_message": status["error_message"], "tools": None}

    if valid_servers:
        check_results = await asyncio.gather(
            *(_check_server(s) for s in valid_servers),
            return_exceptions=True
        )
        for check_result in check_results:
            if isinstance(check_result, Exception):
                logger.error(f"Error during availability check: {check_result}")
                continue
            server_name, status_dict = check_result
            results[server_name] = status_dict

    return results


# Delegate instruction loading to service
async def load_mcp_instructions(
    config_dir_path: Path,
    mcp_servers: list[str],
    session_id: str | None = None,
    include_live_tools: bool = True,
    tool_selections: dict[str, list[str]] | None = None
) -> str:
    """
    Load MCP-specific instruction sections for the provided MCP servers.

    This function delegates to the MCPInstructionService.
    """
    return await _instruction_service.load_mcp_instructions(
        config_dir_path, mcp_servers, session_id, include_live_tools, tool_selections
    )


async def load_available_mcp_instructions(
    config_dir_path: Path,
    enabled_mcp_servers: list[str],
    session_id: str | None = None,
    mcp_ranking: list[dict] | None = None,
    tool_selections: dict[str, list[str]] | None = None
) -> str:
    """
    Load MCP instructions only for enabled AND available servers with priority information.

    This function delegates to the MCPInstructionService.
    """
    return await _instruction_service.load_available_mcp_instructions(
        config_dir_path, enabled_mcp_servers, session_id, mcp_ranking, tool_selections
    )
