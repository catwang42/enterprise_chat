"""
Skills Registry API Routes

This module provides FastAPI routes for interacting with the MCP Skills Registry.
It exposes endpoints to list skills, fetch skill details, check registry health,
and manage cache.

Architecture:
- RESTful API design
- Proper HTTP status codes
- Comprehensive error handling
- Request validation via Pydantic
- Detailed logging for debugging
"""

import logging
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.services.mcp_registry_service import (
    MCPRegistryService,
    SkillContent,
    SkillMetadata,
    SkillsListResponse,
    MCPRegistryError,
    MCPRegistryConnectionError,
    MCPRegistryNotFoundError,
    MCPRegistryTimeoutError,
    get_mcp_registry_service,
)
from app.utils.jwt_utils import get_username_from_request

logger = logging.getLogger(__name__)

# Create the router
skills_registry_router = APIRouter(prefix="/mcp-registry", tags=["Skills Registry"])


# ============================================================================
# Dependency Injection
# ============================================================================

async def get_current_user(request: Request) -> Optional[str]:
    """
    Dependency to get current username from JWT token (optional).

    Returns username for logging purposes, but doesn't enforce authentication
    since the MCP Registry endpoints are public.

    Args:
        request: FastAPI request object

    Returns:
        Username from JWT token if available, otherwise "anonymous"
    """
    try:
        username = get_username_from_request(request)
        return username if username else "anonymous"
    except Exception:
        # No authentication required, return anonymous for logging
        return "anonymous"


def get_registry_service() -> MCPRegistryService:
    """
    Dependency to get the MCP Registry service instance.

    Returns:
        MCPRegistryService singleton instance
    """
    return get_mcp_registry_service()


# ============================================================================
# API Response Models
# ============================================================================

class SkillsListAPIResponse(BaseModel):
    """API response model for skills list endpoint."""

    success: bool = Field(..., description="Whether the request was successful")
    data: SkillsListResponse = Field(..., description="Skills list data with pagination")
    message: Optional[str] = Field(None, description="Optional message")


class SkillDetailAPIResponse(BaseModel):
    """API response model for skill detail endpoint."""

    success: bool = Field(..., description="Whether the request was successful")
    data: SkillContent = Field(..., description="Full skill content and metadata")
    message: Optional[str] = Field(None, description="Optional message")


class AllSkillsAPIResponse(BaseModel):
    """API response model for all skills endpoint."""

    success: bool = Field(..., description="Whether the request was successful")
    data: List[SkillMetadata] = Field(..., description="List of all skills metadata")
    total: int = Field(..., description="Total number of skills")
    message: Optional[str] = Field(None, description="Optional message")


class HealthCheckResponse(BaseModel):
    """API response model for health check endpoint."""

    status: str = Field(..., description="Health status: healthy or unhealthy")
    base_url: str = Field(..., description="Base URL of the registry")
    total_skills: Optional[int] = Field(None, description="Total number of skills (if accessible)")
    error: Optional[str] = Field(None, description="Error message if unhealthy")
    message: str = Field(..., description="Human-readable status message")


class ErrorResponse(BaseModel):
    """Standard error response model."""

    success: bool = Field(False, description="Always false for errors")
    error: str = Field(..., description="Error type")
    message: str = Field(..., description="Error message")
    detail: Optional[str] = Field(None, description="Additional error details")


# ============================================================================
# API Endpoints
# ============================================================================

@skills_registry_router.get(
    "/skills",
    response_model=SkillsListAPIResponse,
    summary="List Skills",
    description="Fetch a paginated list of skills from the MCP Registry"
)
async def list_skills(
    limit: Annotated[int, Query(ge=1, le=100, description="Number of skills per page")] = 50,
    offset: Annotated[int, Query(ge=0, description="Pagination offset")] = 0,
    use_cache: Annotated[bool, Query(description="Whether to use cached results")] = True,
    username: Annotated[str, Depends(get_current_user)] = None,
    service: Annotated[MCPRegistryService, Depends(get_registry_service)] = None,
) -> SkillsListAPIResponse:
    """
    List skills from the MCP Registry with pagination.

    This endpoint fetches skills metadata including:
    - Skill ID, name, and description
    - Author and version information
    - Tags and categories
    - Creation and update timestamps

    Args:
        limit: Number of skills to return (1-100, default: 50)
        offset: Pagination offset (default: 0)
        use_cache: Whether to use cached results (default: True)
        username: Current user (from JWT token)
        service: MCP Registry service instance

    Returns:
        SkillsListAPIResponse with skills data and pagination info

    Raises:
        HTTPException: 500 for connection errors, 504 for timeouts
    """
    logger.info(f"User '{username}' requesting skills list: limit={limit}, offset={offset}")

    try:
        skills_response = await service.list_skills(
            limit=limit,
            offset=offset,
            use_cache=use_cache
        )

        logger.info(f"Successfully returned {len(skills_response.skills)} skills to user '{username}'")

        return SkillsListAPIResponse(
            success=True,
            data=skills_response,
            message=f"Retrieved {len(skills_response.skills)} skills"
        )

    except MCPRegistryTimeoutError as e:
        logger.error(f"Timeout while fetching skills for user '{username}': {e}")
        raise HTTPException(
            status_code=504,
            detail=f"Request to MCP Registry timed out: {str(e)}"
        )
    except MCPRegistryConnectionError as e:
        logger.error(f"Connection error while fetching skills for user '{username}': {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to connect to MCP Registry: {str(e)}"
        )
    except MCPRegistryError as e:
        logger.error(f"Registry error while fetching skills for user '{username}': {e}")
        raise HTTPException(
            status_code=500,
            detail=f"MCP Registry error: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Unexpected error while fetching skills for user '{username}': {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@skills_registry_router.get(
    "/skills/{skill_id}",
    response_model=SkillDetailAPIResponse,
    summary="Get Skill Details",
    description="Fetch detailed content for a specific skill including the prompt"
)
async def get_skill(
    skill_id: str,
    use_cache: Annotated[bool, Query(description="Whether to use cached results")] = True,
    username: Annotated[str, Depends(get_current_user)] = None,
    service: Annotated[MCPRegistryService, Depends(get_registry_service)] = None,
) -> SkillDetailAPIResponse:
    """
    Get detailed content for a specific skill.

    This endpoint fetches complete skill information including:
    - Full skill metadata
    - The actual prompt/instruction content
    - All associated tags and versioning info

    Args:
        skill_id: Unique identifier of the skill
        use_cache: Whether to use cached results (default: True)
        username: Current user (from JWT token)
        service: MCP Registry service instance

    Returns:
        SkillDetailAPIResponse with full skill content

    Raises:
        HTTPException: 404 if skill not found, 500 for connection errors, 504 for timeouts
    """
    logger.info(f"User '{username}' requesting skill details for ID: {skill_id}")

    try:
        skill_content = await service.get_skill(
            skill_id=skill_id,
            use_cache=use_cache
        )

        logger.info(f"Successfully returned skill '{skill_content.name}' (ID: {skill_id}) to user '{username}'")

        return SkillDetailAPIResponse(
            success=True,
            data=skill_content,
            message=f"Retrieved skill: {skill_content.name}"
        )

    except MCPRegistryNotFoundError as e:
        logger.warning(f"Skill not found for user '{username}': {skill_id}")
        raise HTTPException(
            status_code=404,
            detail=f"Skill not found: {skill_id}"
        )
    except MCPRegistryTimeoutError as e:
        logger.error(f"Timeout while fetching skill {skill_id} for user '{username}': {e}")
        raise HTTPException(
            status_code=504,
            detail=f"Request to MCP Registry timed out: {str(e)}"
        )
    except MCPRegistryConnectionError as e:
        logger.error(f"Connection error while fetching skill {skill_id} for user '{username}': {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to connect to MCP Registry: {str(e)}"
        )
    except MCPRegistryError as e:
        logger.error(f"Registry error while fetching skill {skill_id} for user '{username}': {e}")
        raise HTTPException(
            status_code=500,
            detail=f"MCP Registry error: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Unexpected error while fetching skill {skill_id} for user '{username}': {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@skills_registry_router.get(
    "/skills/all/metadata",
    response_model=AllSkillsAPIResponse,
    summary="Get All Skills",
    description="Fetch all skills from the registry (handles pagination automatically)"
)
async def get_all_skills(
    batch_size: Annotated[int, Query(ge=1, le=100, description="Batch size for pagination")] = 100,
    username: Annotated[str, Depends(get_current_user)] = None,
    service: Annotated[MCPRegistryService, Depends(get_registry_service)] = None,
) -> AllSkillsAPIResponse:
    """
    Fetch all skills from the registry.

    This endpoint automatically handles pagination to retrieve all available skills.
    Useful for bulk operations or displaying a complete skills catalog.

    Args:
        batch_size: Number of skills to fetch per batch (1-100, default: 100)
        username: Current user (from JWT token)
        service: MCP Registry service instance

    Returns:
        AllSkillsAPIResponse with all skills metadata

    Raises:
        HTTPException: 500 for connection errors, 504 for timeouts
    """
    logger.info(f"🎯 User '{username}' requesting all skills (batch_size={batch_size})")

    try:
        all_skills = await service.get_all_skills(batch_size=batch_size)

        logger.info(f"✅ Successfully returned all {len(all_skills)} skills to user '{username}'")

        return AllSkillsAPIResponse(
            success=True,
            data=all_skills,
            total=len(all_skills),
            message=f"Retrieved all {len(all_skills)} skills"
        )

    except MCPRegistryTimeoutError as e:
        logger.error(f"Timeout while fetching all skills for user '{username}': {e}")
        raise HTTPException(
            status_code=504,
            detail=f"Request to MCP Registry timed out: {str(e)}"
        )
    except MCPRegistryConnectionError as e:
        logger.error(f"Connection error while fetching all skills for user '{username}': {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to connect to MCP Registry: {str(e)}"
        )
    except MCPRegistryError as e:
        logger.error(f"Registry error while fetching all skills for user '{username}': {e}")
        raise HTTPException(
            status_code=500,
            detail=f"MCP Registry error: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Unexpected error while fetching all skills for user '{username}': {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@skills_registry_router.get(
    "/health",
    response_model=HealthCheckResponse,
    summary="Health Check",
    description="Check the health and connectivity of the MCP Registry service"
)
async def health_check(
    username: Annotated[str, Depends(get_current_user)] = None,
    service: Annotated[MCPRegistryService, Depends(get_registry_service)] = None,
) -> HealthCheckResponse:
    """
    Perform a health check on the MCP Registry service.

    This endpoint verifies:
    - Connectivity to the registry
    - API responsiveness
    - Basic functionality

    Args:
        username: Current user (from JWT token)
        service: MCP Registry service instance

    Returns:
        HealthCheckResponse with status information
    """
    logger.info(f"User '{username}' requesting MCP Registry health check")

    try:
        health_status = await service.health_check()

        logger.info(f"Health check result for user '{username}': {health_status['status']}")

        return HealthCheckResponse(**health_status)

    except Exception as e:
        logger.error(f"Error during health check for user '{username}': {e}", exc_info=True)
        # Return unhealthy status instead of raising exception
        return HealthCheckResponse(
            status="unhealthy",
            base_url=service.base_url if service else "unknown",
            error=str(e),
            message="Health check failed"
        )


@skills_registry_router.post(
    "/cache/clear",
    summary="Clear Cache",
    description="Clear the cached skills data (admin operation)"
)
async def clear_cache(
    username: Annotated[str, Depends(get_current_user)] = None,
    service: Annotated[MCPRegistryService, Depends(get_registry_service)] = None,
) -> dict:
    """
    Clear the MCP Registry service cache.

    This forces fresh data to be fetched on the next request.
    Useful after skills are updated in the registry.

    Args:
        username: Current user (from JWT token)
        service: MCP Registry service instance

    Returns:
        Success message
    """
    logger.info(f"User '{username}' clearing MCP Registry cache")

    try:
        service._clear_cache()

        logger.info(f"Cache cleared successfully by user '{username}'")

        return {
            "success": True,
            "message": "MCP Registry cache cleared successfully"
        }

    except Exception as e:
        logger.error(f"Error clearing cache for user '{username}': {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clear cache: {str(e)}"
        )
