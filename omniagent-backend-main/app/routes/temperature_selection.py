"""
Temperature Selection Routes

This module provides API endpoints for temperature configuration management with
improved separation of concerns using service layers.
"""

import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.services.auth_service import AuthService
from app.services.selection_service import create_temperature_service
from app.storage.connection import get_session
from app.utils.permissions import check_agent_edit_permissions, validate_agent_name

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_TEMPERATURE = 0.0
MIN_TEMPERATURE = 0.0
MAX_TEMPERATURE = 2.0

router = APIRouter(prefix="/temperature-selection", tags=["temperature-selection"])

# Initialize services
auth_service = AuthService()
temperature_service = create_temperature_service()


# Pydantic models
class TemperatureSelectionPermission(BaseModel):
    """Temperature selection permission response."""
    can_change_temperature: bool
    username: str
    locked_temperature: Optional["TemperatureConfiguration"] = None


class TemperatureConfiguration(BaseModel):
    """Temperature configuration for an agent."""
    agent_name: str
    temperature: float
    locked_by: str
    locked_at: str


class SetTemperatureConfigurationRequest(BaseModel):
    """Request to set temperature configuration for an agent."""
    temperature: float

    class Config:
        schema_extra = {
            "example": {
                "temperature": 0.7
            }
        }


class TemperatureConfigurationResponse(BaseModel):
    """Response for temperature configuration operations."""
    success: bool
    message: str
    configuration: TemperatureConfiguration | None = None


# Dependencies
async def get_current_user_info(request: Request) -> tuple[str, list[str]]:
    """Dependency to get current username and groups."""
    return await auth_service.extract_user_info_from_request(request)


# REMOVED: Problematic get_db_session function that bypasses cleanup
# Use Depends(get_session) directly for proper resource management


# Route handlers
@router.get("/permissions/{agent_name}")
async def get_temperature_selection_permissions(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get user permissions for temperature selection for a specific agent."""
    msg = f"Temperature selection permissions request for agent '{agent_name}'"
    # logger.info(msg)

    # Validate agent name
    validate_agent_name(agent_name)

    username, groups = user_info
    msg = f"Checking temperature selection permissions for user '{username}' with groups {groups}"
    # logger.info(msg)

    # Check permissions using service
    can_change = temperature_service.check_user_permissions(username, groups, agent_name)
    msg = f"Temperature selection permission result for '{username}' on '{agent_name}': {can_change}"
    # logger.info(msg)

    # Check for locked temperature configuration
    locked_temperature = None
    temp_config = temperature_service.get_configuration(session, agent_name, username)
    if temp_config:
        locked_temperature = TemperatureConfiguration(
            agent_name=temp_config.agent_name,
            temperature=temp_config.temperature,
            locked_by=temp_config.locked_by,
            locked_at=temp_config.locked_at.isoformat()
        )

    return TemperatureSelectionPermission(
        can_change_temperature=can_change,
        username=username,
        locked_temperature=locked_temperature
    )


@router.get("/config/{agent_name}")
async def get_temperature_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get locked temperature configuration for a specific agent."""
    validate_agent_name(agent_name)
    username, groups = user_info

    temp_config = temperature_service.get_configuration(session, agent_name, username)
    if not temp_config:
        raise HTTPException(status_code=404, detail=f"No temperature configuration found for agent '{agent_name}'")

    return TemperatureConfiguration(
        agent_name=temp_config.agent_name,
        temperature=temp_config.temperature,
        locked_by=temp_config.locked_by,
        locked_at=temp_config.locked_at.isoformat()
    )


@router.post("/config/{agent_name}")
async def set_temperature_configuration(
    agent_name: str,
    request: SetTemperatureConfigurationRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Set (create or update) temperature configuration for a specific agent.
    
    For user-specific agents (like Insights Lab): Users can lock their own configs.
    For other agents: Admin permissions required.
    """
    validate_agent_name(agent_name)
    username, groups = user_info

    # Get user-specific flag (agent already validated above)
    from app.services.agent_service import agent_service
    is_user_specific_agent = agent_service.is_user_specific(agent_name)

    # Check permissions: For user-specific agents, all users can lock their own configs
    # For other agents, require admin permissions
    if not is_user_specific_agent:
        check_agent_edit_permissions(username, groups, agent_name)

    # Validate temperature range
    temperature_service.validate_numeric_range(request.temperature, "Temperature")

    # Set configuration using service
    # For user-specific agents, pass username to create user-specific config
    # For admin agents, pass None to create admin config
    temp_config = temperature_service.set_configuration(
        session, agent_name, username,
        username_for_config=username if is_user_specific_agent else None,
        temperature=request.temperature
    )

    return TemperatureConfigurationResponse(
        success=True,
        message=f"Temperature configuration updated for agent '{agent_name}'",
        configuration=TemperatureConfiguration(
            agent_name=temp_config.agent_name,
            temperature=temp_config.temperature,
            locked_by=temp_config.locked_by,
            locked_at=temp_config.locked_at.isoformat()
        )
    )


@router.delete("/config/{agent_name}")
async def delete_temperature_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Delete temperature configuration for a specific agent.
    
    For user-specific agents (like Insights Lab): Users can delete their own configs.
    For other agents: Admin permissions required.
    """
    validate_agent_name(agent_name)
    username, groups = user_info

    try:
        from app.services.agent_service import agent_service
        is_user_specific_agent = agent_service.is_user_specific(agent_name)
    except Exception:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    # Check permissions: For user-specific agents, all users can delete their own configs
    # For other agents, require admin permissions
    if not is_user_specific_agent:
        check_agent_edit_permissions(username, groups, agent_name)

    # Delete configuration using service
    # For user-specific agents, pass username to delete user-specific config
    # For admin agents, pass None to delete admin config
    deleted = temperature_service.delete_configuration(session, agent_name, username if is_user_specific_agent else None)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"No temperature configuration found for agent '{agent_name}'")

    return TemperatureConfigurationResponse(
        success=True,
        message=f"Temperature configuration removed for agent '{agent_name}'"
    )


@router.get("/config")
async def list_all_temperature_configurations(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """List all temperature configurations. Admin only."""
    username, groups = user_info

    # Check if user has any admin permissions
    if not temperature_service.has_any_admin_permission(groups):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have admin permissions"
        )

    # Get all configurations using service
    configurations = temperature_service.list_all_configurations(session)

    return [
        TemperatureConfiguration(
            agent_name=config.agent_name,
            temperature=config.temperature,
            locked_by=config.locked_by,
            locked_at=config.locked_at.isoformat()
        )
        for config in configurations
    ]


@router.get("/effective-temperature/{agent_name}")
async def get_effective_temperature_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get the effective temperature configuration that would be used by an agent (including locks)."""
    validate_agent_name(agent_name)
    username, groups = user_info

    temp_config = temperature_service.get_configuration(session, agent_name, username)

    if temp_config:
        # Return the locked temperature configuration
        return {
            "agent_name": agent_name,
            "effective_temperature": {
                "temperature": temp_config.temperature,
                "is_locked": True,
                "locked_by": temp_config.locked_by,
                "locked_at": temp_config.locked_at.isoformat()
            },
            "user_can_change": temperature_service.check_user_permissions(username, groups, agent_name),
            "message": f"Using locked temperature: {temp_config.temperature}"
        }

    # No lock, user can select any temperature (subject to permissions)
    can_change = temperature_service.check_user_permissions(username, groups, agent_name)

    return {
        "agent_name": agent_name,
        "effective_temperature": {
            "is_locked": False,
            "user_selectable": True,
            "default_temperature": DEFAULT_TEMPERATURE
        },
        "user_can_change": can_change,
        "message": "No temperature lock - user selection applies" if can_change else "No temperature lock - but user cannot change temperature due to permissions"
    }


@router.get("/test-lock/{agent_name}")
async def test_temperature_lock(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Test if the locked temperature configuration for an agent is valid."""
    validate_agent_name(agent_name)
    username, groups = user_info

    temp_config = temperature_service.get_configuration(session, agent_name, username)

    if not temp_config:
        return {
            "agent_name": agent_name,
            "status": "no_lock",
            "message": "No temperature lock configured for this agent"
        }

    # Test if the locked temperature configuration is valid
    try:
        temperature_service.validate_numeric_range(temp_config.temperature, "Temperature")
        return {
            "agent_name": agent_name,
            "status": "valid",
            "locked_temperature": temp_config.temperature,
            "locked_by": temp_config.locked_by,
            "locked_at": temp_config.locked_at.isoformat(),
            "message": "Locked temperature configuration is valid"
        }
    except HTTPException:
        return {
            "agent_name": agent_name,
            "status": "invalid_range",
            "locked_temperature": temp_config.temperature,
            "message": f"Invalid temperature range: {temp_config.temperature} (must be between {MIN_TEMPERATURE} and {MAX_TEMPERATURE})"
        }
