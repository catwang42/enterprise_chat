"""
FastAPI routes for MCP (Model Context Protocol) server management.

This module contains API routes for checking MCP server availability,
status monitoring, and server health validation.
"""

import logging
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.agents.mcp_selector import check_mcp_servers_availability
from app.utils.jwt_utils import get_username_from_request

logger = logging.getLogger(__name__)

# Create the MCP router
mcp_router = APIRouter(prefix="/mcp", tags=["MCP"])


async def get_current_user_info(request: Request) -> str:
    """Dependency to get current username from JWT token."""
    return get_username_from_request(request)


class MCPAvailabilityRequest(BaseModel):
    """Request model for checking MCP server availability."""
    mcp_servers: List[str] = Field(..., description="List of MCP server names to check")


class MCPToolParameters(BaseModel):
    """Parameters schema for an MCP tool."""
    properties: dict = Field(default_factory=dict, description="Parameter properties schema")
    required: List[str] = Field(default_factory=list, description="List of required parameter names")


class MCPToolInfo(BaseModel):
    """Information about a single MCP tool."""
    name: str = Field(..., description="Name of the tool")
    description: str = Field(..., description="Description of what the tool does")
    parameters: MCPToolParameters = Field(..., description="Tool parameters schema")


class MCPServerStatus(BaseModel):
    """Status of a single MCP server with tool information."""
    server_name: str = Field(..., description="Name of the MCP server")
    available: bool = Field(..., description="Whether the server is available and authenticated")
    error_message: Optional[str] = Field(
        None,
        description="Error message if unavailable (e.g., 'Authentication failed', 'Connection timeout')"
    )
    tools: Optional[List[MCPToolInfo]] = Field(
        None,
        description=(
            "List of ALL available tools from the server (no filtering applied). "
            "Null if server is unavailable or authentication failed. "
            "Note: This returns all tools for discovery - actual tool filtering "
            "is applied during chat via tool_selections parameter."
        )
    )


class MCPAvailabilityResponse(BaseModel):
    """Response model for MCP server availability check."""
    servers: List[MCPServerStatus] = Field(..., description="Status of each MCP server")


@mcp_router.post(
    "/availability",
    response_model=MCPAvailabilityResponse,
    summary="Check MCP Server Availability",
    description="""
Check the availability of MCP servers and retrieve their available tools.

This endpoint performs real connection testing to each specified MCP server,
including authentication and tool discovery. It returns ALL tools from each
server without any filtering - use this for discovery purposes.

**Note:** This endpoint does NOT use tool_selections filtering. To see which
tools are actually enabled for an agent, use `/mcp/effective-config/{agent_name}`.

**Response:**
- For available servers: Returns full list of tools with names, descriptions, and parameter schemas
- For unavailable servers: Returns error message explaining why connection failed

**Common failure reasons:**
- Authentication required but token missing/invalid
- Server unreachable or unhealthy
- Network timeout
"""
)
async def check_mcp_availability(
    request: MCPAvailabilityRequest,
    username: Annotated[str, Depends(get_current_user_info)],
    http_request: Request = None
) -> MCPAvailabilityResponse:
    """
    Check the availability of MCP servers and retrieve their tools.

    This endpoint attempts to connect to each specified MCP server
    and returns their availability status along with detailed information
    about available tools including names, descriptions, and parameters.
    It performs real connection testing including authentication and tool verification.

    Note: This endpoint returns ALL tools without filtering. It does not use
    tool_selections - that filtering is applied only during agent chat execution.

    Args:
        request: Request containing list of MCP server names to check
        username: Current authenticated username (from JWT)
        http_request: HTTP request object for session access

    Returns:
        Response containing availability status and tool information for each server

    Raises:
        HTTPException: If the availability check fails
    """
    try:
        logger.info(f"User '{username}' checking availability for MCP servers: {request.mcp_servers}")

        # Get session ID from request cookies for JWT token extraction
        session_id = None
        if http_request and http_request.cookies:
            session_id = http_request.cookies.get("auth-session")

        # Check availability of all requested servers
        server_statuses = await check_mcp_servers_availability(
            mcp_servers=request.mcp_servers,
            session_id=session_id
        )

        # Convert to response format
        servers = []
        for server_name, status_info in server_statuses.items():
            # Convert tools to Pydantic models if available
            tools_data = None
            if status_info.get("tools"):
                tools_data = [
                    MCPToolInfo(
                        name=tool["name"],
                        description=tool["description"],
                        parameters=MCPToolParameters(
                            properties=tool["parameters"].get("properties", {}),
                            required=tool["parameters"].get("required", [])
                        )
                    )
                    for tool in status_info["tools"]
                ]

            servers.append(MCPServerStatus(
                server_name=server_name,
                available=status_info.get("available", False),
                error_message=status_info.get("error_message"),
                tools=tools_data
            ))

        logger.info(f"MCP availability check completed for user '{username}': {len(servers)} servers checked")

        return MCPAvailabilityResponse(servers=servers)

    except Exception as e:
        logger.error(f"Error checking MCP availability for user '{username}': {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to check MCP server availability: {e!s}"
        )


@mcp_router.get("/status")
async def get_mcp_status(
    username: Annotated[str, Depends(get_current_user_info)]
) -> dict:
    """
    Get general MCP system status and configuration.

    Returns basic information about the MCP system configuration
    and available server types.

    Args:
        username: Current authenticated username (from JWT)

    Returns:
        Dictionary containing MCP system status information
    """
    try:
        logger.info(f"User '{username}' requesting MCP status")

        from app.agents.config.mcp_config import get_mcp_config

        mcp_config = get_mcp_config()
        default_servers = mcp_config.get_default_enabled_servers()
        all_servers = mcp_config.get_server_ids()

        return {
            "status": "operational",
            "default_servers": list(default_servers),
            "supported_servers": all_servers,
            "message": "MCP system is operational"
        }

    except Exception as e:
        logger.error(f"Error getting MCP status for user '{username}': {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get MCP status: {e!s}"
        )
