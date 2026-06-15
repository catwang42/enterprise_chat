"""
Dashboard Tiles Visibility API

This module provides an endpoint for the dashboard to determine which tiles
should be visible to the current user based on the 'hidden' flag and permissions.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.agents.config.permissions import (
    GLOBAL_ADMIN_GROUPS,
    can_view_agent,
    is_tile_admin,
)
from app.apps.registry import portal_registry
from app.routes.system_prompts import get_current_user_info

logger = logging.getLogger(__name__)

router = APIRouter(tags=["dashboard"])


class TileVisibilityResponse(BaseModel):
    """Response model for dashboard tile visibility."""

    viewable_agent_names: list[str]
    admin_agent_names: list[str]  # Agents the user has admin permissions for (can lock/unlock)
    username: str
    is_admin: bool
    groups: list[str]


@router.get("/tiles/visibility", response_model=TileVisibilityResponse)
async def get_dashboard_tile_visibility(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """
    Get which tiles/agents the current user can view in the dashboard.

    This endpoint returns:
    - viewable_agent_names: Agents the user can VIEW (access the chat page)
    - admin_agent_names: Agents the user has ADMIN permissions for (can lock/unlock configurations)

    Permission Logic:
    - Global admins: Can view ALL tiles and have admin permissions for ALL tiles
    - Tile-specific admins: Can view their specific tiles and have admin permissions for those tiles
    - User-only roles: Can view specific tiles but do NOT have admin permissions
    - Regular users: Can view public (non-hidden) tiles only
    """
    username, groups = user_info
    logger.info(f"Dashboard visibility: User '{username}' has groups: {groups}")
    is_admin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)

    # Get all viewable agent names
    # Special handling for non-agent tiles (external links)
    non_agent_tiles = ["funnelytics", "compass", "chatreplay", "monte"]
    viewable_agents = list(non_agent_tiles)  # Always include these
    admin_agents = []  # Agents with admin permissions

    # Add agent-based tiles based on permissions
    all_apps = portal_registry.get_all_apps()
    for app in all_apps.values():
        agent_name = app.get_agent_name()

        # Check view permissions
        if is_admin or can_view_agent(username, groups, agent_name):
            viewable_agents.append(agent_name)

        # Check admin permissions (separate from view permissions)
        if is_tile_admin(username, groups, agent_name):
            admin_agents.append(agent_name)

    logger.info(
        f"Dashboard visibility: User '{username}' can view {len(viewable_agents)} tiles "
        f"and has admin access to {len(admin_agents)} tiles "
        f"(is_global_admin={is_admin}, total_agents={len(all_apps)})"
    )

    return TileVisibilityResponse(
        viewable_agent_names=viewable_agents,
        admin_agent_names=admin_agents,
        username=username,
        is_admin=is_admin,
        groups=groups,
    )

