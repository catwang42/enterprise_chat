"""
Unified Selection Routes

This module provides API endpoints for unified locking/unlocking of all selection types
(model, temperature, extended thinking) with a single operation.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.routes.extended_thinking_selection import (
    MAX_THINKING_BUDGET_TOKENS,
    MIN_THINKING_BUDGET_TOKENS,
)
from app.routes.temperature_selection import (
    MAX_TEMPERATURE,
    MIN_TEMPERATURE,
)
from app.services.auth_service import AuthService
from app.services.cache_service import UnifiedLockStatusCache
from app.services.selection_service import (
    create_extended_thinking_service,
    create_model_service,
    create_temperature_service,
)
from app.storage.connection import get_session_with_timeout
from app.utils.permissions import check_agent_edit_permissions, validate_agent_name

# Configure logging
logger = logging.getLogger(__name__)

# Constants (unified selection specific)
HTTP_NOT_FOUND = 404

# Configuration type names
CONFIG_MODEL = "Model"
CONFIG_TEMPERATURE = "Temperature"
CONFIG_EXTENDED_THINKING = "Extended thinking"

router = APIRouter(prefix="/unified-selection", tags=["unified-selection"])

# Initialize services
auth_service = AuthService()
model_service = create_model_service()
temperature_service = create_temperature_service()
extended_thinking_service = create_extended_thinking_service()

# Initialize cache service
cache_service = UnifiedLockStatusCache()


# Pydantic models
class UnifiedLockRequest(BaseModel):
    """Request to lock all configurations with current values."""
    model_provider: str
    model_name: str
    model_id: str
    temperature: float
    enable_extended_thinking: bool
    thinking_budget_tokens: int


class UnifiedLockStatus(BaseModel):
    """Status of all lock configurations."""
    model_locked: bool
    temperature_locked: bool
    extended_thinking_locked: bool
    any_locked: bool
    all_locked: bool
    # Locked by information
    model_locked_by: str | None = None
    temperature_locked_by: str | None = None
    extended_thinking_locked_by: str | None = None


class UnifiedLockResponse(BaseModel):
    """Response for unified lock operations."""
    success: bool
    message: str
    status: UnifiedLockStatus | None = None
    errors: list[str] = []


# Dependencies
async def get_current_user_info(request: Request) -> tuple[str, list[str]]:
    """Dependency to get current username and groups."""
    return await auth_service.extract_user_info_from_request(request)


# REMOVED: Problematic get_db_session functions that bypass cleanup
# Use Depends(get_session) directly or create proper timeout-protected dependencies





def batch_lock_all(session: Session, agent_name: str, username: str, request: UnifiedLockRequest, is_user_specific_agent: bool = False) -> list[str]:
    """Batch lock all configurations in a single transaction. Returns list of errors.
    
    Args:
        session: Database session
        agent_name: Agent name
        username: Username for locked_by field
        request: Lock request with configuration values
        is_user_specific_agent: Whether this is a user-specific agent
    """
    errors = []

    # Lock model configuration
    try:
        model_service.set_configuration(
            session, agent_name, username,
            username_for_config=username if is_user_specific_agent else None,
            model_provider=request.model_provider,
            model_name=request.model_name,
            model_id=request.model_id
        )
        msg = f"✅ {CONFIG_MODEL} locked for {agent_name}"
        logger.info(msg)
    except Exception as e:
        errors.append(f"{CONFIG_MODEL} lock failed: {e!s}")
        msg = f"❌ {CONFIG_MODEL} lock failed for {agent_name}: {e}"
        logger.exception(msg)

    # Lock temperature configuration
    try:
        temperature_service.set_configuration(
            session, agent_name, username,
            username_for_config=username if is_user_specific_agent else None,
            temperature=request.temperature
        )
        msg = f"✅ {CONFIG_TEMPERATURE} locked for {agent_name}"
        logger.info(msg)
    except Exception as e:
        errors.append(f"{CONFIG_TEMPERATURE} lock failed: {e!s}")
        msg = f"❌ {CONFIG_TEMPERATURE} lock failed for {agent_name}: {e}"
        logger.exception(msg)

    # Lock extended thinking configuration
    try:
        extended_thinking_service.set_configuration(
            session, agent_name, username,
            username_for_config=username if is_user_specific_agent else None,
            enable_extended_thinking=request.enable_extended_thinking,
            thinking_budget_tokens=request.thinking_budget_tokens
        )
        msg = f"✅ {CONFIG_EXTENDED_THINKING} locked for {agent_name}"
        logger.info(msg)
    except Exception as e:
        errors.append(f"{CONFIG_EXTENDED_THINKING} lock failed: {e!s}")
        msg = f"❌ {CONFIG_EXTENDED_THINKING} lock failed for {agent_name}: {e}"
        logger.exception(msg)

    return errors


def batch_unlock_all(session: Session, agent_name: str, username: str = None) -> list[str]:
    """Batch unlock all configurations in a single transaction. Returns list of errors.
    
    Args:
        session: Database session
        agent_name: Agent name
        username: Username for user-specific agents (None for admin agents)
    """
    errors = []

    # Unlock model configuration
    try:
        model_service.delete_configuration(session, agent_name, username)
        msg = f"✅ {CONFIG_MODEL} unlocked for {agent_name}"
        logger.info(msg)
    except HTTPException as e:
        if e.status_code != HTTP_NOT_FOUND:  # 404 is OK for non-existent locks
            errors.append(f"{CONFIG_MODEL} unlock failed: {e.detail}")
            msg = f"❌ {CONFIG_MODEL} unlock failed for {agent_name}: {e.detail}"
            logger.exception(msg)
    except Exception as e:
        errors.append(f"{CONFIG_MODEL} unlock failed: {e!s}")
        msg = f"❌ {CONFIG_MODEL} unlock failed for {agent_name}: {e}"
        logger.exception(msg)

    # Unlock temperature configuration
    try:
        temperature_service.delete_configuration(session, agent_name, username)
        msg = f"✅ {CONFIG_TEMPERATURE} unlocked for {agent_name}"
        logger.info(msg)
    except HTTPException as e:
        if e.status_code != HTTP_NOT_FOUND:  # 404 is OK for non-existent locks
            errors.append(f"{CONFIG_TEMPERATURE} unlock failed: {e.detail}")
            msg = f"❌ {CONFIG_TEMPERATURE} unlock failed for {agent_name}: {e.detail}"
            logger.exception(msg)
    except Exception as e:
        errors.append(f"{CONFIG_TEMPERATURE} unlock failed: {e!s}")
        msg = f"❌ {CONFIG_TEMPERATURE} unlock failed for {agent_name}: {e}"
        logger.exception(msg)

    # Unlock extended thinking configuration
    try:
        extended_thinking_service.delete_configuration(session, agent_name, username)
        msg = f"✅ {CONFIG_EXTENDED_THINKING} unlocked for {agent_name}"
        logger.info(msg)
    except HTTPException as e:
        if e.status_code != HTTP_NOT_FOUND:  # 404 is OK for non-existent locks
            errors.append(f"{CONFIG_EXTENDED_THINKING} unlock failed: {e.detail}")
            msg = f"❌ {CONFIG_EXTENDED_THINKING} unlock failed for {agent_name}: {e.detail}"
            logger.exception(msg)
    except Exception as e:
        errors.append(f"{CONFIG_EXTENDED_THINKING} unlock failed: {e!s}")
        msg = f"❌ {CONFIG_EXTENDED_THINKING} unlock failed for {agent_name}: {e}"
        logger.exception(msg)

    return errors


def get_batch_status(session: Session, agent_name: str, username: str = None) -> UnifiedLockStatus:
    """Get unified status using a single session for all checks.
    
    Args:
        session: Database session
        agent_name: Agent name
        username: Username for user-specific agents (None for admin agents)
    """
    model_config = model_service.get_configuration(session, agent_name, username)
    temperature_config = temperature_service.get_configuration(session, agent_name, username)
    extended_thinking_config = extended_thinking_service.get_configuration(session, agent_name, username)

    model_locked = model_config is not None
    temperature_locked = temperature_config is not None
    extended_thinking_locked = extended_thinking_config is not None

    return UnifiedLockStatus(
        model_locked=model_locked,
        temperature_locked=temperature_locked,
        extended_thinking_locked=extended_thinking_locked,
        any_locked=model_locked or temperature_locked or extended_thinking_locked,
        all_locked=model_locked and temperature_locked and extended_thinking_locked,
        model_locked_by=model_config.locked_by if model_config else None,
        temperature_locked_by=temperature_config.locked_by if temperature_config else None,
        extended_thinking_locked_by=extended_thinking_config.locked_by if extended_thinking_config else None
    )





# Route handlers
@router.get("/status/{agent_name}")
async def get_unified_lock_status(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session_with_timeout)]
) -> UnifiedLockStatus:
    """Get the current unified lock status for all selection types."""
    # Validate agent name
    validate_agent_name(agent_name)

    username, groups = user_info

    # Get user-specific flag (agent already validated above)
    from app.services.agent_service import agent_service
    is_user_specific_agent = agent_service.is_user_specific(agent_name)

    # Check Redis cache first to reduce DB pressure
    cached_status = cache_service.get_status(agent_name)
    if cached_status:
        return cached_status

    # Use batch function for status check - single session, reduces connection pressure
    # For user-specific agents, pass username to check user configs
    # For admin agents, pass None to check admin configs
    status = get_batch_status(session, agent_name, username if is_user_specific_agent else None)

    # Cache the result in Redis
    cache_service.cache_status(agent_name, status)

    return status


@router.post("/lock/{agent_name}")
async def lock_all_configurations(
    agent_name: str,
    request: UnifiedLockRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session_with_timeout)]
) -> UnifiedLockResponse:
    """Lock all three configurations (model, temperature, extended thinking) with the provided values.
    
    For user-specific agents (like Insights Lab): Users can lock their own configs.
    For other agents: Admin permissions required.
    """
    # Validate agent name
    validate_agent_name(agent_name)

    username, groups = user_info

    # Get user-specific flag (agent already validated above)
    from app.services.agent_service import agent_service
    is_user_specific_agent = agent_service.is_user_specific(agent_name)

    # Check permissions: For user-specific agents, all users can lock their own configs
    # For other agents, require admin permissions
    if not is_user_specific_agent:
        check_agent_edit_permissions(username, groups, agent_name)

    errors = []

    try:
        # Validate temperature range using imported constants
        if not (MIN_TEMPERATURE <= request.temperature <= MAX_TEMPERATURE):
            raise HTTPException(
                status_code=400,
                detail=f"Temperature must be between {MIN_TEMPERATURE} and {MAX_TEMPERATURE}"
            )

        # Validate thinking budget tokens range
        if not (MIN_THINKING_BUDGET_TOKENS <= request.thinking_budget_tokens <= MAX_THINKING_BUDGET_TOKENS):
            raise HTTPException(
                status_code=400,
                detail=f"Thinking budget tokens must be between {MIN_THINKING_BUDGET_TOKENS} and {MAX_THINKING_BUDGET_TOKENS}"
            )

        # Invalidate Redis cache since we're changing the lock status
        cache_service.invalidate_status(agent_name)

        # Use batch function for all configurations - single transaction, reduces connection pressure
        # Pass is_user_specific_agent flag so batch_lock_all can handle user-specific configs correctly
        errors = batch_lock_all(session, agent_name, username, request, is_user_specific_agent)

        # Get updated status using batch function
        # For user-specific agents, pass username to check user configs
        # For admin agents, pass None to check admin configs
        status = get_batch_status(session, agent_name, username if is_user_specific_agent else None)

        # Cache the new status in Redis
        cache_service.cache_status(agent_name, status)

        if errors:
            return UnifiedLockResponse(
                success=False,
                message=f"Some configurations failed to lock: {', '.join(errors)}",
                status=status,
                errors=errors
            )

        return UnifiedLockResponse(
            success=True,
            message="All configurations locked successfully",
            status=status
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("❌ Unified lock failed for %s", agent_name)
        raise HTTPException(status_code=500, detail=f"Internal server error: {e!s}") from e


@router.delete("/unlock/{agent_name}")
async def unlock_all_configurations(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session_with_timeout)]
) -> UnifiedLockResponse:
    """Unlock all three configurations (model, temperature, extended thinking).
    
    For user-specific agents (like Insights Lab): Users can unlock their own configs.
    For other agents: Admin permissions required.
    """
    # Validate agent name
    validate_agent_name(agent_name)

    username, groups = user_info

    try:
        from app.services.agent_service import agent_service
        is_user_specific_agent = agent_service.is_user_specific(agent_name)
    except Exception:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    # Check permissions: For user-specific agents, all users can unlock their own configs
    # For other agents, require admin permissions
    if not is_user_specific_agent:
        check_agent_edit_permissions(username, groups, agent_name)

    errors = []

    try:
        # Invalidate Redis cache since we're changing the lock status
        cache_service.invalidate_status(agent_name)

        # Use batch function for all unlocks - single transaction, reduces connection pressure
        # For user-specific agents, pass username to delete user-specific configs
        # For admin agents, pass None to delete admin configs
        errors = batch_unlock_all(session, agent_name, username if is_user_specific_agent else None)

        # Get updated status using batch function
        # For user-specific agents, pass username to check user configs
        # For admin agents, pass None to check admin configs
        status = get_batch_status(session, agent_name, username if is_user_specific_agent else None)

        # Cache the new status in Redis
        cache_service.cache_status(agent_name, status)

        if errors:
            return UnifiedLockResponse(
                success=False,
                message=f"Some configurations failed to unlock: {', '.join(errors)}",
                status=status,
                errors=errors
            )

        return UnifiedLockResponse(
            success=True,
            message="All configurations unlocked successfully",
            status=status
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("❌ Unified unlock failed for %s", agent_name)
        raise HTTPException(status_code=500, detail=f"Internal server error: {e!s}") from e
