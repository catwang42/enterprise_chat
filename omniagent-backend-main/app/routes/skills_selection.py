"""
Skills Selection API Routes

This module provides FastAPI routes for managing user skill selections.
Users can save, lock, unlock, and delete their skill preferences for different agents.

Architecture:
- RESTful API design
- User-specific and global configurations
- Lock mechanism to prevent accidental modifications
- Proper HTTP status codes
- Comprehensive error handling
- Request validation via Pydantic
- Detailed logging for debugging
"""

import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.storage.connection import get_session
from app.storage.user_skills_repository import UserSkillsRepository
from app.utils.jwt_utils import get_username_from_request

logger = logging.getLogger(__name__)

# Create the router
skills_selection_router = APIRouter(prefix="/mcp-registry", tags=["Skills Selection"])


# ============================================================================
# API Request/Response Models
# ============================================================================

class SaveSkillsRequest(BaseModel):
    """Request model for saving skill selections (user-specific or global)."""

    agent_name: str = Field(..., description="Agent name (e.g., 'insights_generation', 'rca')")
    skill_ids: list[str] = Field(..., description="List of selected skill IDs")
    is_global: bool = Field(default=False, description="If True, saves as global/admin config for all users (requires admin permission)")


class LockSkillsRequest(BaseModel):
    """Request model for locking skill configuration."""

    skill_ids: list[str] | None = Field(default=None, description="Optional: Currently selected skill IDs to save before locking. If not provided, locks existing config or creates empty config.")


class UserSkillsResponse(BaseModel):
    """Response model for user skill selections with lock information."""

    success: bool = Field(..., description="Whether the request was successful")
    agent_name: str = Field(..., description="Agent name")
    skill_ids: list[str] = Field(..., description="List of selected skill IDs")
    is_locked: bool = Field(default=False, description="Whether this configuration is locked")
    locked_by: str | None = Field(None, description="Username who locked this configuration")
    locked_at: str | None = Field(None, description="ISO timestamp when locked")
    is_global: bool = Field(default=False, description="Whether this is a global configuration")
    config_source: str | None = Field(None, description="Source of config: user_specific, global, or none")
    message: str | None = Field(None, description="Optional message")


# ============================================================================
# User Skill Selection Endpoints
# ============================================================================

@skills_selection_router.get(
    "/user-skills/{agent_name}",
    response_model=UserSkillsResponse,
    summary="Get User's Selected Skills",
    description="Fetch the user's selected skills for a specific agent with lock information"
)
async def get_user_skills(
    agent_name: str,
    request: Request,
) -> UserSkillsResponse:
    """
    Get user's selected skill IDs for a specific agent with lock status.

    Returns both the skill IDs and whether the configuration is locked.

    Args:
        agent_name: Agent name (e.g., 'insights-lab')
        request: FastAPI request object

    Returns:
        UserSkillsResponse with selected skill IDs and lock information

    Raises:
        HTTPException: 401 if not authenticated, 500 for server errors
    """
    # Get username from JWT token
    username = get_username_from_request(request)
    if not username:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    logger.info(f"User '{username}' requesting skills for agent '{agent_name}'")

    try:
        db = next(get_session())
        skill_info = UserSkillsRepository.get_user_skills_with_lock_info(
            db, username, agent_name
        )

        logger.info(
            f"Returned {len(skill_info['skill_ids'])} skills for user '{username}' "
            f"and agent '{agent_name}' (locked={skill_info['is_locked']})"
        )

        return {
            "success": True,
            "agent_name": agent_name,
            "skill_ids": skill_info["skill_ids"],
            "is_locked": skill_info["is_locked"],
            "locked_by": skill_info["locked_by"],
            "locked_at": skill_info["locked_at"].isoformat() if skill_info["locked_at"] else None,
            "is_global": skill_info["is_global"],
            "config_source": skill_info["config_source"],
            "message": f"Retrieved {len(skill_info['skill_ids'])} selected skills"
        }

    except Exception as e:
        # If table doesn't exist, return empty list (graceful degradation)
        logger.warning(
            f"Could not fetch skills from database: {type(e).__name__}: {e}. "
            f"Returning empty list."
        )
        return {
            "success": True,
            "agent_name": agent_name,
            "skill_ids": [],
            "is_locked": False,
            "locked_by": None,
            "locked_at": None,
            "is_global": False,
            "config_source": "error",
            "message": "Database not ready - using empty list"
        }


@skills_selection_router.post(
    "/user-skills/test",
    summary="Test Endpoint",
    description="Test endpoint to debug"
)
async def test_save_endpoint(request: Request) -> dict:
    """Test endpoint"""
    try:
        body = await request.json()
        logger.info(f"🧪 TEST: Received body: {body}")
        return {"status": "ok", "received": body}
    except Exception as e:
        logger.error(f"🧪 TEST ERROR: {e}", exc_info=True)
        return {"status": "error", "error": str(e)}


@skills_selection_router.post(
    "/user-skills",
    summary="Save Skill Selection",
    description="Save skill selection for a specific agent (checks lock status)"
)
async def save_user_skills(
    request: Request,
) -> dict:
    """
    Save skill selection for a specific agent.

    Checks if configuration is locked before allowing updates.
    Returns 403 if configuration is locked.

    Supports two modes:
    - User-specific (is_global=False): Each user has their own preferences (e.g., Insights Lab)
    - Global (is_global=True): Admin config applies to all users (e.g., RCA, Geo POI)

    Args:
        request: FastAPI request object

    Returns:
        UserSkillsResponse with saved skill IDs

    Raises:
        HTTPException: 401 if not authenticated, 403 if locked or trying to save global without permission, 500 for server errors
    """
    # Get username from JWT token
    username = get_username_from_request(request)
    if not username:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    # Parse request body
    body_data = await request.json()
    logger.info(f"💾 RAW REQUEST: user='{username}', body={body_data}")

    agent_name = body_data.get("agent_name")
    skill_ids = body_data.get("skill_ids", [])

    # CRITICAL: Always default is_global to False for regular saves
    # Only allow True if explicitly sent AND user has permissions
    is_global_from_request = body_data.get("is_global")
    if is_global_from_request is True:
        logger.warning(f"⚠️ User '{username}' attempting to save as GLOBAL config for agent '{agent_name}'")
        is_global = True
    else:
        # Default to user-specific (not global)
        is_global = False
        if is_global_from_request is not None:
            logger.info(f"Ignoring is_global={is_global_from_request}, defaulting to False")

    if not agent_name:
        raise HTTPException(status_code=400, detail="agent_name is required")
    if not isinstance(skill_ids, list):
        raise HTTPException(status_code=400, detail="skill_ids must be an array")

    # Check permissions for global configs
    if is_global:
        from app.agents.config.permissions import can_edit_agent
        from app.routes.system_prompts import extract_user_info_from_request
        _, groups = await extract_user_info_from_request(request)

        if not can_edit_agent(groups, agent_name):
            logger.error(
                f"❌ PERMISSION DENIED: User '{username}' tried to save GLOBAL config "
                f"for agent '{agent_name}' without admin permissions"
            )
            raise HTTPException(
                status_code=403,
                detail=f"User '{username}' does not have admin permissions for agent '{agent_name}'"
            )
        logger.info(f"✅ User '{username}' has admin permissions for GLOBAL save")

    config_type = "GLOBAL/ADMIN" if is_global else "USER-SPECIFIC"
    logger.info(
        f"💾 User '{username}' saving {len(skill_ids)} {config_type} skills "
        f"for agent '{agent_name}'. Skill IDs: {skill_ids}, is_global={is_global}"
    )

    try:
        db = next(get_session())
        logger.info("🔧 Database session obtained, calling repository...")

        success, error_msg = UserSkillsRepository.save_user_skills(
            db=db,
            username=username,
            agent_name=agent_name,
            skill_ids=skill_ids,
            is_global=is_global,
            created_by=username if is_global else None
        )

        if not success:
            # Check if it's a lock error
            if error_msg and "locked" in error_msg.lower():
                logger.warning(f"🔒 Configuration is locked: {error_msg}")
                raise HTTPException(status_code=403, detail=error_msg)
            logger.error(f"❌ Repository returned success=False: {error_msg}")
            raise HTTPException(
                status_code=500,
                detail=error_msg or "Failed to save skills"
            )

        logger.info(
            f"✅ Successfully saved {len(skill_ids)} {config_type} skills "
            f"for agent '{agent_name}' (by user '{username}')"
        )

        # Clear agent cache to ensure new skills are loaded on next conversation
        try:
            from app.streaming.agent_config import clear_agent_cache
            clear_agent_cache()
            logger.info(f"🔄 Cleared agent cache after skill save for agent '{agent_name}'")
        except Exception as cache_error:
            logger.warning(f"⚠️ Could not clear agent cache: {cache_error}")

        return {
            "success": True,
            "agent_name": agent_name,
            "skill_ids": skill_ids,
            "message": f"Saved {len(skill_ids)} {config_type.lower()} skills successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        # If database fails (table doesn't exist), log error but don't fail the request
        logger.error(
            f"❌ Database error saving skills: {type(e).__name__}: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail=f"Database error: {e!s}"
        )


@skills_selection_router.post(
    "/user-skills/{agent_name}/lock",
    summary="Lock Skill Configuration",
    description="Lock skill configuration to prevent modifications"
)
async def lock_user_skills(
    agent_name: str,
    request: Request,
) -> dict:
    """
    Lock skill configuration for a specific agent.

    For user-specific agents: Users can lock their own configuration
    For global agents: Only admins can lock the configuration

    **Request Body (Optional)**:
    - skill_ids: List[str] - Currently selected skill IDs to save before locking.
                             If not provided, locks existing config or creates empty config.

    **Behavior**:
    - If config exists: Locks it with current skill_ids (or updates if new skill_ids provided)
    - If no config exists: Creates new config with provided skill_ids (or empty []) and locks it

    Returns:
        Success message with lock status

    Raises:
        HTTPException: 401 if not authenticated, 403 if not authorized, 500 if config creation fails
    """
    username = get_username_from_request(request)
    if not username:
        raise HTTPException(status_code=401, detail="Authentication required")

    # Validate agent exists and determine if it's user-specific or global
    from app.services.agent_service import agent_service
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")
    is_user_specific_agent = agent_service.is_user_specific(agent_name)

    # For global agents (not user-specific), require admin permissions
    if not is_user_specific_agent:
        from app.agents.config.permissions import can_edit_agent
        from app.routes.system_prompts import extract_user_info_from_request
        _, groups = await extract_user_info_from_request(request)

        if not can_edit_agent(groups, agent_name):
            logger.error(
                f"❌ PERMISSION DENIED: User '{username}' tried to lock GLOBAL agent "
                f"'{agent_name}' without admin permissions"
            )
            raise HTTPException(
                status_code=403,
                detail=f"User '{username}' does not have admin permissions to lock agent '{agent_name}'"
            )
        logger.info(f"✅ User '{username}' has admin permissions for GLOBAL agent '{agent_name}'")

    # Parse optional request body
    provided_skill_ids = None
    try:
        body_data = await request.json()
        logger.info(f"🔒 Lock request RAW body: {body_data}")

        if "skill_ids" in body_data:
            provided_skill_ids = body_data.get("skill_ids")
            logger.info(f"🔒 Received skill_ids from request: {provided_skill_ids} (type: {type(provided_skill_ids).__name__})")

            if provided_skill_ids is None:
                logger.warning("⚠️ skill_ids is None in request body")
            elif not isinstance(provided_skill_ids, list):
                logger.warning(f"⚠️ skill_ids is not a list: {type(provided_skill_ids).__name__}, value: {provided_skill_ids}")
                provided_skill_ids = None
            elif len(provided_skill_ids) == 0:
                logger.warning("⚠️ skill_ids is an empty array [] - user selected no skills OR frontend didn't send selections")
        else:
            logger.warning("⚠️ No 'skill_ids' key found in request body - frontend may not be sending selected skills")
            provided_skill_ids = None
    except Exception as e:
        # No body provided or malformed JSON - that's OK, we'll use existing config
        logger.error(f"❌ Failed to parse request body: {e}", exc_info=True)
        provided_skill_ids = None

    agent_config_type = "USER-SPECIFIC" if is_user_specific_agent else "GLOBAL"
    logger.info(
        f"User '{username}' requesting to lock {agent_config_type} agent '{agent_name}' "
        f"with provided_skill_ids={provided_skill_ids}"
    )

    try:
        db = next(get_session())

        # First, check what type of config exists
        skill_info = UserSkillsRepository.get_user_skills_with_lock_info(db, username, agent_name)

        # Determine which skill_ids to use
        if skill_info["config_source"] == "none":
            # No config exists - use provided skill_ids or empty array
            skill_ids_to_save = provided_skill_ids if provided_skill_ids is not None else []

            # WARNING: Creating config with zero skills
            if len(skill_ids_to_save) == 0:
                logger.warning(
                    f"⚠️⚠️⚠️ CREATING CONFIG WITH ZERO SKILLS for agent '{agent_name}' ⚠️⚠️⚠️\n"
                    f"If user selected skills in UI, this is a BUG - frontend must send 'skill_ids' in request body.\n"
                    f"Expected: {{'skill_ids': ['113', '114', ...]}}\n"
                    f"Received: {{'skill_ids': {provided_skill_ids}}}"
                )

            logger.info(
                f"No config found for agent '{agent_name}', creating new {agent_config_type} config with "
                f"{len(skill_ids_to_save)} skills before lock: {skill_ids_to_save}"
            )

            # Create new config entry with correct is_global and username based on agent type
            # For global agents: is_global=True, username=None
            # For user-specific agents: is_global=False, username=username
            config_username = username if is_user_specific_agent else None
            config_is_global = not is_user_specific_agent

            success, error_msg = UserSkillsRepository.save_user_skills(
                db=db,
                username=config_username,  # None for global agents
                agent_name=agent_name,
                skill_ids=skill_ids_to_save,
                is_global=config_is_global,  # True for global agents, False for user-specific
                created_by=username  # Always track who created it
            )

            if not success:
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to create skill configuration: {error_msg}"
                )

            # Re-fetch skill_info after creation
            skill_info = UserSkillsRepository.get_user_skills_with_lock_info(db, username, agent_name)

            logger.info(
                f"Created {agent_config_type} config for agent '{agent_name}' with {len(skill_ids_to_save)} skills, "
                f"proceeding with lock"
            )
        elif provided_skill_ids is not None:
            # Config exists, but user provided new skill_ids - update before locking
            logger.info(
                f"Config exists for agent '{agent_name}', updating with {len(provided_skill_ids)} "
                f"skills before lock"
            )

            success, error_msg = UserSkillsRepository.save_user_skills(
                db=db,
                username=username if not skill_info["is_global"] else None,
                agent_name=agent_name,
                skill_ids=provided_skill_ids,
                is_global=skill_info["is_global"],
                created_by=username
            )

            if not success:
                # Check if it's a lock error (can't update while locked)
                if error_msg and "locked" in error_msg.lower():
                    raise HTTPException(status_code=403, detail=error_msg)
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to update skill configuration: {error_msg}"
                )

            # Re-fetch after update
            skill_info = UserSkillsRepository.get_user_skills_with_lock_info(db, username, agent_name)

        is_global = skill_info["is_global"]

        # Check if already locked
        if skill_info["is_locked"]:
            return {
                "success": True,
                "message": f"Configuration already locked by '{skill_info['locked_by']}'",
                "is_locked": True,
                "locked_by": skill_info["locked_by"],
                "locked_at": skill_info["locked_at"].isoformat() if skill_info["locked_at"] else None,
                "skill_ids": skill_info["skill_ids"]
            }

        # Perform lock
        success = UserSkillsRepository.lock_user_skills(
            db=db,
            username=username if not is_global else None,
            agent_name=agent_name,
            locked_by=username,
            is_global=is_global
        )

        if not success:
            raise HTTPException(
                status_code=500,
                detail="Failed to lock skill configuration"
            )

        # Clear agent cache
        try:
            from app.streaming.agent_config import clear_agent_cache
            clear_agent_cache()
        except Exception as cache_error:
            logger.warning(f"Could not clear agent cache: {cache_error}")

        # Re-fetch to get the final state
        final_skill_info = UserSkillsRepository.get_user_skills_with_lock_info(db, username, agent_name)

        config_type = "global" if is_global else "user-specific"
        return {
            "success": True,
            "message": f"Successfully locked {config_type} skill configuration for agent '{agent_name}'",
            "is_locked": True,
            "locked_by": username,
            "locked_at": datetime.utcnow().isoformat(),
            "skill_ids": final_skill_info["skill_ids"]
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error locking skills: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to lock skills: {e!s}")


@skills_selection_router.post(
    "/user-skills/{agent_name}/unlock",
    summary="Unlock Skill Configuration",
    description="Unlock skill configuration to allow modifications"
)
async def unlock_user_skills(
    agent_name: str,
    request: Request,
) -> dict:
    """
    Unlock skill configuration for a specific agent.

    For user-specific agents: Users can unlock their own configuration
    For global agents: Only admins can unlock the configuration

    Returns:
        Success message

    Raises:
        HTTPException: 401 if not authenticated, 403 if not authorized, 404 if no config found
    """
    username = get_username_from_request(request)
    if not username:
        raise HTTPException(status_code=401, detail="Authentication required")

    logger.info(f"User '{username}' requesting to unlock skills for agent '{agent_name}'")

    try:
        db = next(get_session())

        # First, check what type of config exists
        skill_info = UserSkillsRepository.get_user_skills_with_lock_info(db, username, agent_name)

        if skill_info["config_source"] == "none":
            raise HTTPException(
                status_code=404,
                detail=f"No skill configuration found for agent '{agent_name}'"
            )

        is_global = skill_info["is_global"]

        # Permission check for global configs
        if is_global:
            from app.agents.config.permissions import can_edit_agent
            from app.routes.system_prompts import extract_user_info_from_request
            _, groups = await extract_user_info_from_request(request)

            if not can_edit_agent(groups, agent_name):
                raise HTTPException(
                    status_code=403,
                    detail=f"User '{username}' does not have admin permissions to unlock agent '{agent_name}'"
                )

        # Check if already unlocked
        if not skill_info["is_locked"]:
            return {
                "success": True,
                "message": "Configuration already unlocked",
                "is_locked": False
            }

        # Perform unlock
        success = UserSkillsRepository.unlock_user_skills(
            db=db,
            username=username if not is_global else None,
            agent_name=agent_name,
            is_global=is_global
        )

        if not success:
            raise HTTPException(
                status_code=500,
                detail="Failed to unlock skill configuration"
            )

        # Clear agent cache
        try:
            from app.streaming.agent_config import clear_agent_cache
            clear_agent_cache()
        except Exception as cache_error:
            logger.warning(f"Could not clear agent cache: {cache_error}")

        config_type = "global" if is_global else "user-specific"
        return {
            "success": True,
            "message": f"Successfully unlocked {config_type} skill configuration for agent '{agent_name}'",
            "is_locked": False
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error unlocking skills: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to unlock skills: {e!s}")


@skills_selection_router.delete(
    "/user-skills/{agent_name}/{skill_id}",
    summary="Remove a Specific Skill",
    description="Remove a specific skill from user's selection for an agent (checks lock status)"
)
async def delete_user_skill(
    agent_name: str,
    skill_id: str,
    request: Request,
) -> dict:
    """
    Remove a specific skill from user's selection.

    Checks if configuration is locked before allowing deletion.

    Args:
        agent_name: Agent name
        skill_id: Skill ID to remove
        request: FastAPI request object

    Returns:
        Success message

    Raises:
        HTTPException: 401 if not authenticated, 403 if locked, 404 if skill not found, 500 for server errors
    """
    # Get username from JWT token
    username = get_username_from_request(request)
    if not username:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    logger.info(
        f"User '{username}' removing skill '{skill_id}' "
        f"for agent '{agent_name}'"
    )

    try:
        db = next(get_session())
        success, error_msg = UserSkillsRepository.delete_user_skill(
            db, username, agent_name, skill_id
        )

        if not success:
            # Check if it's a lock error
            if error_msg and "locked" in error_msg.lower():
                logger.warning(f"🔒 Configuration is locked: {error_msg}")
                raise HTTPException(status_code=403, detail=error_msg)
            raise HTTPException(
                status_code=404,
                detail=error_msg or f"Skill '{skill_id}' not found in user's selection"
            )

        # Clear agent cache to ensure changes are reflected on next conversation
        try:
            from app.streaming.agent_config import clear_agent_cache
            clear_agent_cache()
            logger.info(f"🔄 Cleared agent cache after skill deletion for agent '{agent_name}'")
        except Exception as cache_error:
            logger.warning(f"⚠️ Could not clear agent cache: {cache_error}")

        return {
            "success": True,
            "message": f"Skill '{skill_id}' removed successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting skill: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete skill: {e!s}"
        )


@skills_selection_router.get(
    "/permissions/{agent_name}",
    summary="Check User Permissions for Agent",
    description="Check if the current user has admin permissions to edit skills for a specific agent"
)
async def check_user_permissions(
    agent_name: str,
    request: Request,
) -> dict:
    """
    Check if the current user has admin permissions for a specific agent.

    Returns admin status which determines if user can edit global skills or only view them.
    Uses the same permission logic as system prompts and MCP configuration.

    Args:
        agent_name: Agent name to check permissions for
        request: FastAPI request object

    Returns:
        Dict with is_admin flag and agent_name

    Raises:
        HTTPException: 401 if not authenticated
    """
    # Reuse existing verified JWT extraction from system_prompts.py
    # This ensures consistent behavior and proper JWT verification
    from app.routes.system_prompts import extract_user_info_from_request

    username, groups = await extract_user_info_from_request(request)

    if not username or username == "anonymous":
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    # Check if user has admin permissions using the same logic as system prompts/MCP
    from app.agents.config.permissions import can_edit_agent
    is_admin = can_edit_agent(groups, agent_name)

    logger.info(
        f"Permission check: user '{username}' "
        f"{'HAS' if is_admin else 'DOES NOT HAVE'} admin access "
        f"to '{agent_name}' (groups: {groups})"
    )

    return {
        "success": True,
        "agent_name": agent_name,
        "is_admin": is_admin,
        "username": username,
    }
