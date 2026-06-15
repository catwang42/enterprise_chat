"""
Extended Thinking Selection Routes

This module provides API endpoints for extended thinking configuration management with
improved separation of concerns using service layers.
"""

import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.services.auth_service import AuthService
from app.services.selection_service import create_extended_thinking_service
from app.storage.connection import get_session
from app.streaming.constants import DEFAULT_THINKING_BUDGET_TOKENS
from app.utils.permissions import check_agent_edit_permissions, validate_agent_name

# Configure logging
logger = logging.getLogger(__name__)

# Constants
MIN_THINKING_BUDGET_TOKENS = 1000
MAX_THINKING_BUDGET_TOKENS = 100000
DEFAULT_ENABLE_EXTENDED_THINKING = False

router = APIRouter(prefix="/extended-thinking-selection", tags=["extended-thinking-selection"])

# Initialize services
auth_service = AuthService()
extended_thinking_service = create_extended_thinking_service()


# Pydantic models
class ExtendedThinkingSelectionPermission(BaseModel):
    """Extended thinking selection permission response."""
    can_change_extended_thinking: bool
    username: str
    locked_extended_thinking: Optional["ExtendedThinkingConfiguration"] = None


class ExtendedThinkingConfiguration(BaseModel):
    """Extended thinking configuration for an agent."""
    agent_name: str
    enable_extended_thinking: bool
    thinking_budget_tokens: int
    locked_by: str
    locked_at: str


class SetExtendedThinkingConfigurationRequest(BaseModel):
    """Request to set extended thinking configuration for an agent."""
    enable_extended_thinking: bool
    thinking_budget_tokens: int


class ExtendedThinkingConfigurationResponse(BaseModel):
    """Response for extended thinking configuration operations."""
    success: bool
    message: str
    configuration: Optional[ExtendedThinkingConfiguration] = None


# Dependencies
async def get_current_user_info(request: Request) -> tuple[str, list[str]]:
    """Dependency to get current username and groups."""
    return await auth_service.extract_user_info_from_request(request)


# REMOVED: Problematic get_db_session function that bypasses cleanup
# Use Depends(get_session) directly for proper resource management


# Route handlers
@router.get("/permissions/{agent_name}")
async def get_extended_thinking_selection_permissions(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get user permissions for extended thinking selection for a specific agent."""
    msg = f"Extended thinking selection permissions request for agent '{agent_name}'"
    # logger.info(msg)

    # Validate agent name
    validate_agent_name(agent_name)

    username, groups = user_info
    msg = f"Checking extended thinking selection permissions for user '{username}' with groups {groups}"
    # logger.info(msg)

    # Check permissions using service
    can_change = extended_thinking_service.check_user_permissions(username, groups, agent_name)
    msg = f"Extended thinking selection permission result for '{username}' on '{agent_name}': {can_change}"
    # logger.info(msg)

    # Check for locked extended thinking configuration
    locked_extended_thinking = None
    config = extended_thinking_service.get_configuration(session, agent_name)
    if config:
        locked_extended_thinking = ExtendedThinkingConfiguration(
            agent_name=config.agent_name,
            enable_extended_thinking=config.enable_extended_thinking,
            thinking_budget_tokens=config.thinking_budget_tokens,
            locked_by=config.locked_by,
            locked_at=config.locked_at.isoformat()
        )

    return ExtendedThinkingSelectionPermission(
        can_change_extended_thinking=can_change,
        username=username,
        locked_extended_thinking=locked_extended_thinking
    )


@router.get("/config/{agent_name}")
async def get_extended_thinking_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get locked extended thinking configuration for a specific agent."""
    validate_agent_name(agent_name)
    username, groups = user_info

    config = extended_thinking_service.get_configuration(session, agent_name)
    if not config:
        raise HTTPException(status_code=404, detail=f"No extended thinking configuration found for agent '{agent_name}'")

    return ExtendedThinkingConfiguration(
        agent_name=config.agent_name,
        enable_extended_thinking=config.enable_extended_thinking,
        thinking_budget_tokens=config.thinking_budget_tokens,
        locked_by=config.locked_by,
        locked_at=config.locked_at.isoformat()
    )


@router.post("/config/{agent_name}")
async def set_extended_thinking_configuration(
    agent_name: str,
    request: SetExtendedThinkingConfigurationRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Set (create or update) extended thinking configuration for a specific agent. Admin only."""
    validate_agent_name(agent_name)
    username, groups = user_info

    # Check admin permissions
    check_agent_edit_permissions(username, groups, agent_name)

    # Validate thinking budget tokens range
    if not (MIN_THINKING_BUDGET_TOKENS <= request.thinking_budget_tokens <= MAX_THINKING_BUDGET_TOKENS):
        raise HTTPException(
            status_code=400,
            detail=f"Thinking budget tokens must be between {MIN_THINKING_BUDGET_TOKENS} and {MAX_THINKING_BUDGET_TOKENS}"
        )

    # Set configuration using service
    config = extended_thinking_service.set_configuration(
        session,
        agent_name,
        username,
        enable_extended_thinking=request.enable_extended_thinking,
        thinking_budget_tokens=request.thinking_budget_tokens
    )

    return ExtendedThinkingConfigurationResponse(
        success=True,
        message=f"Extended thinking configuration updated for agent '{agent_name}'",
        configuration=ExtendedThinkingConfiguration(
            agent_name=config.agent_name,
            enable_extended_thinking=config.enable_extended_thinking,
            thinking_budget_tokens=config.thinking_budget_tokens,
            locked_by=config.locked_by,
            locked_at=config.locked_at.isoformat()
        )
    )


@router.delete("/config/{agent_name}")
async def delete_extended_thinking_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Delete extended thinking configuration for a specific agent. Admin only."""
    validate_agent_name(agent_name)
    username, groups = user_info

    # Check admin permissions
    check_agent_edit_permissions(username, groups, agent_name)

    # Delete configuration using service
    deleted = extended_thinking_service.delete_configuration(session, agent_name)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"No extended thinking configuration found for agent '{agent_name}'")

    return ExtendedThinkingConfigurationResponse(
        success=True,
        message=f"Extended thinking configuration removed for agent '{agent_name}'"
    )


@router.get("/config")
async def list_all_extended_thinking_configurations(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """List all extended thinking configurations. Admin only."""
    username, groups = user_info

    # Check if user has any admin permissions
    if not extended_thinking_service.has_any_admin_permission(groups):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have admin permissions"
        )

    # Get all configurations using service
    configurations = extended_thinking_service.list_all_configurations(session)

    return [
        ExtendedThinkingConfiguration(
            agent_name=config.agent_name,
            enable_extended_thinking=config.enable_extended_thinking,
            thinking_budget_tokens=config.thinking_budget_tokens,
            locked_by=config.locked_by,
            locked_at=config.locked_at.isoformat()
        )
        for config in configurations
    ]


@router.get("/effective-extended-thinking/{agent_name}")
async def get_effective_extended_thinking_configuration(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get the effective extended thinking configuration that would be used by an agent (including locks)."""
    validate_agent_name(agent_name)
    username, groups = user_info

    config = extended_thinking_service.get_configuration(session, agent_name)

    if config:
        # Return the locked extended thinking configuration
        return {
            "agent_name": agent_name,
            "effective_extended_thinking": {
                "enable_extended_thinking": config.enable_extended_thinking,
                "thinking_budget_tokens": config.thinking_budget_tokens,
                "is_locked": True,
                "locked_by": config.locked_by,
                "locked_at": config.locked_at.isoformat()
            },
            "user_can_change": extended_thinking_service.check_user_permissions(username, groups, agent_name),
            "message": f"Using locked extended thinking: {config.enable_extended_thinking}"
        }

    # No lock, user can select any extended thinking setting (subject to permissions)
    can_change = extended_thinking_service.check_user_permissions(username, groups, agent_name)

    return {
        "agent_name": agent_name,
        "effective_extended_thinking": {
            "is_locked": False,
            "user_selectable": True,
            "default_enable_extended_thinking": DEFAULT_ENABLE_EXTENDED_THINKING,
            "default_thinking_budget_tokens": DEFAULT_THINKING_BUDGET_TOKENS
        },
        "user_can_change": can_change,
        "message": "No extended thinking lock - user selection applies" if can_change else "No extended thinking lock - but user cannot change extended thinking due to permissions"
    }


@router.get("/test-lock/{agent_name}")
async def test_extended_thinking_lock(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Test if the locked extended thinking configuration for an agent is valid."""
    validate_agent_name(agent_name)
    username, groups = user_info

    config = extended_thinking_service.get_configuration(session, agent_name)

    if not config:
        return {
            "agent_name": agent_name,
            "status": "no_lock",
            "message": "No extended thinking lock configured for this agent"
        }

    # Test if the locked extended thinking configuration is valid
    if not (1000 <= config.thinking_budget_tokens <= 100000):
        return {
            "agent_name": agent_name,
            "status": "invalid_range",
            "locked_thinking_budget_tokens": config.thinking_budget_tokens,
            "message": f"Invalid thinking budget tokens range: {config.thinking_budget_tokens} (must be between 1000 and 100000)"
        }

    return {
        "agent_name": agent_name,
        "status": "valid",
        "locked_enable_extended_thinking": config.enable_extended_thinking,
        "locked_thinking_budget_tokens": config.thinking_budget_tokens,
        "locked_by": config.locked_by,
        "locked_at": config.locked_at.isoformat(),
        "message": "Locked extended thinking configuration is valid"
    }
