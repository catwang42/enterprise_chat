"""
Model Selection Routes

This module provides API endpoints for model configuration management with
improved separation of concerns using service layers.
"""

import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.services.model_defaults import (
    DEFAULT_LLM_PROVIDER,
    get_default_model_for_provider,
)
from app.services.auth_service import AuthService
from app.services.selection_service import create_model_service
from app.storage.connection import get_session
from app.utils.permissions import check_agent_edit_permissions, validate_agent_name

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_MODEL = get_default_model_for_provider(DEFAULT_LLM_PROVIDER)

router = APIRouter(prefix="/model-selection", tags=["model-selection"])

# Initialize services
auth_service = AuthService()
model_service = create_model_service()


# Pydantic models
class ModelSelectionPermission(BaseModel):
    """Model selection permission response."""
    can_change_model: bool
    username: str
    locked_model: Optional["ModelConfiguration"] = None


class ModelConfiguration(BaseModel):
    """Model configuration for an agent."""
    agent_name: str
    model_provider: str
    model_name: str
    model_id: str
    locked_by: str
    locked_at: str


class SetModelConfigurationRequest(BaseModel):
    """Request to set model configuration for an agent."""
    model_provider: str
    model_name: str
    model_id: str


class ModelConfigurationResponse(BaseModel):
    """Response for model configuration operations."""
    success: bool
    message: str
    configuration: ModelConfiguration | None = None


# Dependencies
async def get_current_user_info(request: Request) -> tuple[str, list[str]]:
    """Dependency to get current username and groups."""
    return await auth_service.extract_user_info_from_request(request)


# REMOVED: Problematic get_db_session function that bypasses cleanup
# Use Depends(get_session) directly for proper resource management


# Route handlers
@router.get("/permissions/{agent_name}")
async def get_model_selection_permissions(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get user permissions for model selection for a specific agent."""
    # Validate agent name using centralized utility
    validate_agent_name(agent_name)

    username, groups = user_info

    # Check permissions using service
    can_change = model_service.check_user_permissions(username, groups, agent_name)
    msg = f"Model selection permission result for '{username}' on '{agent_name}': {can_change}"
    # logger.info(msg)

    # Check for locked model configuration
    locked_model = None
    model_config = model_service.get_configuration(session, agent_name, username)
    if model_config:
        locked_model = ModelConfiguration(
            agent_name=model_config.agent_name,
            model_provider=model_config.model_provider,
            model_name=model_config.model_name,
            model_id=model_config.model_id,
            locked_by=model_config.locked_by,
            locked_at=model_config.locked_at.isoformat()
        )

    return ModelSelectionPermission(
        can_change_model=can_change,
        username=username,
        locked_model=locked_model
    )


@router.get("/config/{agent_name}")
async def get_model_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get locked model configuration for a specific agent."""
    validate_agent_name(agent_name)
    username, groups = user_info

    model_config = model_service.get_configuration(session, agent_name, username)
    if not model_config:
        raise HTTPException(status_code=404, detail=f"No model configuration found for agent '{agent_name}'")

    return ModelConfiguration(
        agent_name=model_config.agent_name,
        model_provider=model_config.model_provider,
        model_name=model_config.model_name,
        model_id=model_config.model_id,
        locked_by=model_config.locked_by,
        locked_at=model_config.locked_at.isoformat()
    )


@router.post("/config/{agent_name}")
async def set_model_configuration(
    agent_name: str,
    request: SetModelConfigurationRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Set (create or update) model configuration for a specific agent.
    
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

    # Set configuration using service
    # For user-specific agents, pass username to create user-specific config
    # For admin agents, pass None to create admin config
    model_config = model_service.set_configuration(
        session,
        agent_name,
        username,  # For locked_by field
        username_for_config=username if is_user_specific_agent else None,  # For user-specific configs
        model_provider=request.model_provider,
        model_name=request.model_name,
        model_id=request.model_id
    )

    return ModelConfigurationResponse(
        success=True,
        message=f"Model configuration updated for agent '{agent_name}'",
        configuration=ModelConfiguration(
            agent_name=model_config.agent_name,
            model_provider=model_config.model_provider,
            model_name=model_config.model_name,
            model_id=model_config.model_id,
            locked_by=model_config.locked_by,
            locked_at=model_config.locked_at.isoformat()
        )
    )


@router.delete("/config/{agent_name}")
async def delete_model_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Delete model configuration for a specific agent.
    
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
    deleted = model_service.delete_configuration(session, agent_name, username if is_user_specific_agent else None)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"No model configuration found for agent '{agent_name}'")

    return ModelConfigurationResponse(
        success=True,
        message=f"Model configuration removed for agent '{agent_name}'"
    )


@router.get("/config")
async def list_all_model_configurations(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """List all model configurations. Admin only."""
    username, groups = user_info

    # Check if user has any admin permissions
    if not model_service.has_any_admin_permission(groups):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have admin permissions"
        )

    # Get all configurations using service
    configurations = model_service.list_all_configurations(session)

    return [
        ModelConfiguration(
            agent_name=config.agent_name,
            model_provider=config.model_provider,
            model_name=config.model_name,
            model_id=config.model_id,
            locked_by=config.locked_by,
            locked_at=config.locked_at.isoformat()
        )
        for config in configurations
    ]


@router.get("/effective-model/{agent_name}")
async def get_effective_model_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get the effective model configuration that would be used by an agent (including locks)."""
    validate_agent_name(agent_name)
    username, groups = user_info

    model_config = model_service.get_configuration(session, agent_name, username)

    if model_config:
        # Return the locked model configuration
        return {
            "agent_name": agent_name,
            "effective_model": {
                "model_provider": model_config.model_provider,
                "model_name": model_config.model_name,
                "model_id": model_config.model_id,
                "is_locked": True,
                "locked_by": model_config.locked_by,
                "locked_at": model_config.locked_at.isoformat()
            },
            "user_can_change": model_service.check_user_permissions(username, groups, agent_name),
            "message": f"Using locked model: {model_config.model_name}"
        }

    # No lock, user can select any model (subject to permissions)
    can_change = model_service.check_user_permissions(username, groups, agent_name)

    return {
        "agent_name": agent_name,
        "effective_model": {
            "is_locked": False,
            "user_selectable": True,
            "default_model": DEFAULT_MODEL
        },
        "user_can_change": can_change,
        "message": "No model lock - user selection applies" if can_change else "No model lock - but user cannot change model due to permissions"
    }
