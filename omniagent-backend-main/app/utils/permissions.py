"""
Permission Utilities

Centralized permission checking functions for agent configurations.
Since all configuration types (model, temperature, extended thinking) use the same
tile-level permissions, these utilities provide a single source of truth.
"""

import logging
from typing import Any

from fastapi import HTTPException

from app.agents.config.permissions import can_edit_agent
from app.services.agent_service import agent_service

logger = logging.getLogger(__name__)


def validate_agent_name(agent_name: str) -> None:
    """
    Validate that agent name exists.

    Checks the in-memory registry first, then falls back to the database
    for dynamically created agents that may not yet be in the registry.

    Args:
        agent_name: The agent name to validate

    Raises:
        HTTPException: 404 if agent name is not found
    """
    if agent_service.exists(agent_name):
        return

    # Fallback: check database for agents not yet in registry
    try:
        from app.storage.agent_type_repository import AgentTypeDefinitionRepository
        from app.storage.connection import get_session

        session_gen = get_session()
        session = next(session_gen)
        try:
            repo = AgentTypeDefinitionRepository(session)
            if repo.exists(agent_name):
                from app.apps.registry import portal_registry
                portal_registry.reload_all()
                return
        finally:
            session.close()
    except Exception:
        pass

    raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")


def check_agent_edit_permissions(username: str, groups: list[str], agent_name: str) -> None:
    """
    Check if user has admin permissions to edit any configuration for an agent.

    Since permissions are tile-level (not configuration-type-level), this single
    check applies to model, temperature, and extended thinking configurations.

    Args:
        username: Username for logging/error messages
        groups: List of OIDC groups/roles
        agent_name: The agent name to check permissions for

    Raises:
        HTTPException: 403 if user doesn't have admin permissions
    """
    if not can_edit_agent(groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have admin permission to configure '{agent_name}'"
        )

    msg = f"✅ User '{username}' has admin permission to configure '{agent_name}'"
    logger.info(msg)


def check_user_permissions(username: str, groups: list[str], agent_name: str, permission_checker: Any) -> bool:
    """
    Check if user can change configuration for specific agent using custom permission checker.

    Args:
        username: Username for logging
        groups: List of OIDC groups/roles
        agent_name: The agent name to check
        permission_checker: Function to check specific permissions

    Returns:
        True if user has permission, False otherwise
    """
    result = permission_checker(groups, agent_name)

    if result:
        msg = f"User '{username}' granted control access to '{agent_name}'"
        logger.info(msg)
    else:
        msg = f"User '{username}' denied control access to '{agent_name}'"
        logger.info(msg)

    return result


def validate_numeric_range(value: float, field_name: str, valid_range: tuple[float, float]) -> None:
    """
    Validate that a numeric value is within the valid range.

    Args:
        value: The value to validate
        field_name: Name of the field (for error messages)
        valid_range: Tuple of (min, max) valid values

    Raises:
        HTTPException: 400 if value is outside valid range
    """
    if not (valid_range[0] <= value <= valid_range[1]):
        raise HTTPException(
            status_code=400,
            detail=f"{field_name} must be between {valid_range[0]} and {valid_range[1]}"
        )


def has_any_admin_permission(groups: list[str]) -> bool:
    """
    Check if user has any admin permissions for any agent.

    Args:
        groups: List of OIDC groups/roles

    Returns:
        True if user has admin permission for at least one agent
    """
    for app in agent_service.get_all_apps().values():
        if can_edit_agent(groups, app.get_agent_name()):
            return True
    return False


def check_user_change_permissions(username: str, groups: list[str], agent_name: str, permission_checker: Any) -> bool:
    """
    Check if user can change configuration for specific agent using custom permission checker.

    This is used for non-admin operations like model selection for insights_generation
    where regular users can change settings.

    Args:
        username: Username for logging
        groups: List of OIDC groups/roles
        agent_name: The agent name to check
        permission_checker: Function to check specific permissions (e.g., can_change_model)

    Returns:
        True if user has permission, False otherwise
    """
    result = permission_checker(groups, agent_name)

    if result:
        logger.info(f"User '{username}' granted change permission for '{agent_name}'")
    else:
        logger.info(f"User '{username}' denied change permission for '{agent_name}'")

    return result


def check_mcp_edit_permissions(username: str, groups: list[str], agent_name: str) -> None:
    """
    Check if user has admin permissions to edit MCP configuration for an agent.

    Args:
        username: Username for logging/error messages
        groups: List of OIDC groups/roles
        agent_name: The agent name to check permissions for

    Raises:
        HTTPException: 403 if user doesn't have admin permissions
    """
    # Import here to avoid circular dependencies
    from app.agents.config.permissions import can_edit_agent

    if not can_edit_agent(groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have admin permission to configure MCP servers for '{agent_name}'"
        )

    msg = f"✅ User '{username}' has admin permission to configure MCP for '{agent_name}'"
    logger.info(msg)
