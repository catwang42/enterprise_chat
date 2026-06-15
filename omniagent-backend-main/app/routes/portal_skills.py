"""
Portal Skills API Routes

Provides REST endpoints for the private portal skill registry.
Skills here are stored directly in analytics-portal's own DB and scoped
to a specific restricted tile — they do NOT appear in the public
mcp-server-registry.

Endpoint summary:
  GET    /portal-skills/tiles                — Tiles the caller is an admin of (for dropdown)
  POST   /portal-skills/marketplace/import   — Bulk import via .claude-plugin/marketplace.json
  POST   /portal-skills/                     — Register one skill by GitLab file path
  GET    /portal-skills/                     — List accessible skills (tile-scoped)
  GET    /portal-skills/{id}                 — Get skill detail + full content
  PUT    /portal-skills/{id}                 — Update name / description / tags
  PUT    /portal-skills/{id}/refresh         — Re-pull SKILL.md from GitLab
  DELETE /portal-skills/{id}                 — Soft-delete
  GET    /portal-skills/{id}/files           — List all files in the skill's GitLab directory
  GET    /portal-skills/{id}/files/content   — Fetch raw content of any file

Write access: only the skill owner (created_by == username) or a tile admin.
Read access: owner, or any user whose OIDC groups include the skill's tile.
"""

import asyncio
import json
import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.storage.connection import SessionLocal
from app.storage.portal_skills_repository import (
    get_accessible_portal_skills,
    get_portal_skill_by_id,
    soft_delete_portal_skill,
    update_portal_skill,
)
from app.storage.user_skills_repository import UserSkillsRepository
from app.services.portal_skill_service import (
    get_skill_file_content_from_gitlab,
    list_skill_directory_files,
    refresh_skill_from_gitlab,
    register_single_skill,
    sync_marketplace_from_gitlab,
)
from app.utils.jwt_utils import get_username_from_request, get_user_groups_from_request
from app.agents.config.permissions import (
    get_user_admin_tiles,
    get_user_accessible_tiles,
)

logger = logging.getLogger(__name__)

portal_skills_router = APIRouter(prefix="/portal-skills", tags=["Portal Skills"])


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------


def _get_username(request: Request) -> str:
    try:
        username = get_username_from_request(request)
        return username or "anonymous"
    except Exception:
        return "anonymous"


def _get_groups(request: Request) -> list[str]:
    try:
        return get_user_groups_from_request(request)
    except Exception:
        return []


def _assert_can_write(skill_created_by: str, caller: str) -> None:
    """Raise 403 if caller is not the skill owner."""
    if skill_created_by != caller:
        raise HTTPException(
            status_code=403,
            detail="Only the skill owner can modify it.",
        )


def _assert_can_update_metadata(skill, user_groups: list[str]) -> None:
    """Raise 403 if caller is not a tile admin of the skill's tile."""
    tile_name = skill.tile_name
    if not tile_name:
        raise HTTPException(status_code=403, detail="Access denied")

    admin_tiles = set(get_user_admin_tiles(user_groups))
    if tile_name in admin_tiles:
        return

    raise HTTPException(
        status_code=403,
        detail="Only tile admins can update this skill.",
    )


def _assert_can_refresh(skill, caller: str, user_groups: list[str], agent_name: Optional[str]) -> None:
    """
    Raise 403 if caller is not allowed to refresh the skill.

    Allowed:
    - Skill owner
    - Any tile admin of the skill's tile
    - Any tile member (admin OR user-role) when refresh is triggered from
      Insights Lab context
    """
    if skill.created_by == caller:
        return

    tile_name = skill.tile_name
    if not tile_name:
        raise HTTPException(status_code=403, detail="Access denied")

    admin_tiles = set(get_user_admin_tiles(user_groups))
    if tile_name in admin_tiles:
        return

    # Insights Lab is user-specific. Allow tile users to refresh private skills
    # for experiment workflows if they have LDAP access to the skill's tile.
    is_insights_context = (agent_name or "").strip().lower() in {
        "insights_generation",
        "insights-lab",
        "ace_insights_lab",
        "ace-insights-lab",
    }
    if is_insights_context:
        accessible_tiles = set(get_user_accessible_tiles(user_groups))
        if tile_name in accessible_tiles:
            return

    raise HTTPException(
        status_code=403,
        detail="Only tile admins can refresh this skill (Insights Lab tile users are also allowed).",
    )


def _assert_agent_skills_unlocked(session, username: str, agent_name: Optional[str]) -> None:
    """
    Optional lock guard tied to the current agent's skill selection config.

    If agent_name is provided and that config is locked, management actions
    (refresh/delete) are blocked to match modal lock semantics.
    """
    if not agent_name:
        return

    lock_info = UserSkillsRepository.get_user_skills_with_lock_info(
        db=session,
        username=username,
        agent_name=agent_name,
    )
    if lock_info.get("is_locked"):
        raise HTTPException(
            status_code=403,
            detail=(
                f"Skills are locked for agent '{agent_name}' by "
                f"'{lock_info.get('locked_by') or 'administrator'}'. "
                "Unlock skills first to refresh or delete private skills."
            ),
        )


def _can_read_skill(skill, _username: str, user_groups: list[str]) -> bool:
    """Return True if the user may read the skill."""
    if skill.tile_name is None:
        return False  # Unscoped skill — hidden from all users
    accessible = get_user_accessible_tiles(user_groups)
    return skill.tile_name in accessible


def _looks_like_encrypted_content(content: Optional[str]) -> bool:
    """Detect encrypted-at-rest payload shape used by EncryptedText."""
    if not content or not isinstance(content, str):
        return False
    try:
        payload = json.loads(content)
    except Exception:
        return False
    return isinstance(payload, dict) and "n" in payload and "c" in payload


async def _resolve_skill_content_for_ui(skill_id: int, gitlab_file_path: str, cached_content: Optional[str]) -> Optional[str]:
    """
    Ensure UI receives plaintext content.

    ``cached_content`` is normally already plaintext (ORM decrypts transparently).
    If decryption fails and ciphertext leaks through, fall back to fetching the
    raw file directly from GitLab.
    """
    if not _looks_like_encrypted_content(cached_content):
        return cached_content

    logger.warning(
        "Ciphertext detected in cached portal skill content for skill %d; "
        "falling back to GitLab content for UI response",
        skill_id,
    )
    try:
        return await asyncio.get_event_loop().run_in_executor(
            None, lambda: get_skill_file_content_from_gitlab(skill_id, gitlab_file_path)
        )
    except Exception as exc:
        logger.error(
            "Failed to fetch plaintext content from GitLab for skill %d: %s",
            skill_id,
            exc,
            exc_info=True,
        )
        return None


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class MarketplaceImportRequest(BaseModel):
    gitlab_project_id: str = Field(..., description="GitLab project ID or path")
    tile_name: Optional[str] = Field(
        None,
        description="Restricted tile these skills belong to. NULL = owner-only (legacy).",
    )


class RegisterSkillRequest(BaseModel):
    name: str = Field(..., description="Display name for the skill")
    description: str = Field(..., description="Short description of what the skill does")
    gitlab_project_id: str = Field(..., description="GitLab project ID or path")
    gitlab_file_path: str = Field(..., description="Path to SKILL.md inside the project")
    tile_name: str = Field(..., description="Restricted tile this skill belongs to")
    author: str = Field(..., min_length=1, description="Skill author LDAP")
    tags: Optional[list[str]] = Field(None, description="Skill tags / categories")


class UpdateSkillRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    author: Optional[str] = None
    tags: Optional[list[str]] = None


class SkillResponse(BaseModel):
    """Serialised representation of a PortalSkill row."""

    id: str  # prefixed as "portal:{id}" for frontend disambiguation
    name: str
    description: str
    gitlab_project_id: str
    gitlab_project_path: Optional[str] = None
    gitlab_file_path: str
    gitlab_default_branch: Optional[str] = None
    file_content: Optional[str] = None  # omitted in list responses
    created_by: str
    author: str
    tags: Optional[list[str]] = None
    status: str
    tile_name: Optional[str] = None
    can_manage: bool = False
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    @classmethod
    def from_orm(
        cls,
        skill,
        include_content: bool = True,
        can_manage: bool = False,
    ) -> "SkillResponse":
        return cls(
            id=f"portal:{skill.id}",
            name=skill.name,
            description=skill.description,
            gitlab_project_id=skill.gitlab_project_id,
            gitlab_project_path=skill.gitlab_project_path,
            gitlab_file_path=skill.gitlab_file_path,
            gitlab_default_branch=skill.gitlab_default_branch,
            file_content=skill.file_content if include_content else None,
            created_by=skill.created_by,
            author=skill.author,
            tags=skill.tags,
            status=skill.status,
            tile_name=skill.tile_name,
            can_manage=can_manage,
            created_at=skill.created_at.isoformat() if skill.created_at else None,
            updated_at=skill.updated_at.isoformat() if skill.updated_at else None,
        )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@portal_skills_router.get(
    "/tiles",
    summary="List restricted tiles the caller is an admin of",
)
async def list_admin_tiles(request: Request) -> dict:
    """
    Returns the tile names (and display labels) the calling user is an admin of.
    Used to populate the tile dropdown in the Register Skill form.

    Only restricted tiles are returned — open tiles cannot own private skills.
    """
    groups = _get_groups(request)
    tiles = get_user_admin_tiles(groups)

    # Build a friendlier display label from the snake_case agent name
    def _label(name: str) -> str:
        return name.replace("_", " ").title()

    return {
        "success": True,
        "data": [{"name": t, "label": _label(t)} for t in tiles],
    }


@portal_skills_router.post(
    "/marketplace/import",
    summary="Bulk import skills via marketplace.json",
)
async def import_marketplace(
    body: MarketplaceImportRequest,
    request: Request,
) -> dict:
    """
    Read ``.claude-plugin/marketplace.json`` from the given GitLab project,
    discover all plugin skill directories, fetch each ``SKILL.md``, and
    upsert them as portal skills.

    Skills removed from the marketplace JSON since the last import are
    soft-deleted automatically.
    """
    username = _get_username(request)
    groups = _get_groups(request)
    admin_tiles = set(get_user_admin_tiles(groups))

    if body.tile_name:
        if body.tile_name not in admin_tiles:
            raise HTTPException(
                status_code=403,
                detail=f"You are not an admin of tile '{body.tile_name}'.",
            )

    logger.info(
        "User '%s' triggering marketplace import for project '%s' (tile=%s)",
        username, body.gitlab_project_id, body.tile_name,
    )

    try:
        result = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: sync_marketplace_from_gitlab(
                gitlab_project_id=body.gitlab_project_id,
                imported_by=username,
                tile_name=body.tile_name,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Marketplace import failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Import failed: {exc}")

    return {"success": True, **result}


@portal_skills_router.post(
    "/",
    summary="Register a single skill from GitLab",
    status_code=201,
)
async def register_skill(
    body: RegisterSkillRequest,
    request: Request,
) -> dict:
    """
    Register one skill by pointing to a SKILL.md in a GitLab repo.

    The caller must be an admin of the specified tile.  The tile must be
    configured as restricted (open tiles cannot own private skills).
    """
    username = _get_username(request)
    groups = _get_groups(request)
    author = body.author.strip()
    if not author:
        raise HTTPException(status_code=422, detail="Author is required")
    admin_tiles = set(get_user_admin_tiles(groups))

    # Validate: caller must be tile admin
    if body.tile_name not in admin_tiles:
        raise HTTPException(
            status_code=403,
            detail=f"You are not an admin of tile '{body.tile_name}'. "
                   "Only tile admins can register private skills.",
        )

    # Validate: tile must be restricted
    try:
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(body.tile_name)
        if app and not app.is_restricted():
            raise HTTPException(
                status_code=422,
                detail=f"Tile '{body.tile_name}' is not restricted. "
                       "Private skills can only be registered for restricted tiles.",
            )
    except HTTPException:
        raise
    except Exception:
        pass  # Registry unavailable — allow and let tile_name stand

    logger.info(
        "User '%s' registering skill '%s' for tile '%s' from %s/%s",
        username, body.name, body.tile_name, body.gitlab_project_id, body.gitlab_file_path,
    )

    try:
        skill = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: register_single_skill(
                gitlab_project_id=body.gitlab_project_id,
                gitlab_file_path=body.gitlab_file_path,
                name=body.name,
                description=body.description,
                created_by=username,
                author=author,
                tags=body.tags,
                tile_name=body.tile_name,
            ),
        )
    except ValueError as exc:
        status = 409 if "already exists" in str(exc) else 422
        raise HTTPException(status_code=status, detail=str(exc))
    except Exception as exc:
        logger.error("Skill registration failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Registration failed: {exc}")

    return {"success": True, "data": SkillResponse.from_orm(skill).model_dump()}


@portal_skills_router.get(
    "/",
    summary="List portal skills accessible to the caller",
)
async def list_skills(
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    request: Request = None,
) -> dict:
    """
    Return portal skills visible to the current user.

    Applies the tile-scoped permission model:
    - Skills with a ``tile_name`` are visible to all users whose OIDC groups
      include that tile (admin OR user role).
    - No owner/global-admin bypass is applied.
    - Insights Lab users automatically see skills from every tile they belong to
      — no extra configuration needed.
    """
    username = _get_username(request)
    groups = _get_groups(request)
    accessible_tiles = get_user_accessible_tiles(groups)
    admin_tiles = set(get_user_admin_tiles(groups))

    with SessionLocal() as session:
        skills, total = get_accessible_portal_skills(
            session=session,
            username=username,
            accessible_tiles=accessible_tiles,
            limit=limit,
            offset=offset,
        )
        items = [
            SkillResponse.from_orm(
                s,
                include_content=False,
                can_manage=bool(s.tile_name and s.tile_name in admin_tiles),
            ).model_dump()
            for s in skills
        ]

    return {"success": True, "data": items, "total": total}


@portal_skills_router.get(
    "/{skill_id}",
    summary="Get portal skill detail (includes full SKILL.md content)",
)
async def get_skill(skill_id: int, request: Request) -> dict:
    username = _get_username(request)
    groups = _get_groups(request)
    admin_tiles = set(get_user_admin_tiles(groups))

    with SessionLocal() as session:
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            raise HTTPException(status_code=404, detail=f"Portal skill {skill_id} not found")
        if not _can_read_skill(skill, username, groups):
            raise HTTPException(status_code=403, detail="Access denied")
        data = SkillResponse.from_orm(
            skill,
            include_content=True,
            can_manage=bool(skill.tile_name and skill.tile_name in admin_tiles),
        ).model_dump()
        data["file_content"] = await _resolve_skill_content_for_ui(
            skill_id=skill_id,
            gitlab_file_path=skill.gitlab_file_path,
            cached_content=data.get("file_content"),
        )

    return {"success": True, "data": data}


@portal_skills_router.put(
    "/{skill_id}",
    summary="Update skill metadata (name, description, author, tags)",
)
async def update_skill(skill_id: int, body: UpdateSkillRequest, request: Request) -> dict:
    groups = _get_groups(request)

    with SessionLocal() as session:
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            raise HTTPException(status_code=404, detail=f"Portal skill {skill_id} not found")
        _assert_can_update_metadata(skill, groups)

        updated = update_portal_skill(
            session=session,
            skill_id=skill_id,
            name=body.name,
            description=body.description,
            author=body.author,
            tags=body.tags,
        )
        session.commit()
        data = SkillResponse.from_orm(updated, include_content=False).model_dump()

    return {"success": True, "data": data}


@portal_skills_router.put(
    "/{skill_id}/refresh",
    summary="Re-pull SKILL.md from GitLab and update cached content",
)
async def refresh_skill(skill_id: int, request: Request) -> dict:
    username = _get_username(request)
    groups = _get_groups(request)
    agent_name = request.query_params.get("agent_name")

    with SessionLocal() as session:
        _assert_agent_skills_unlocked(session, username, agent_name)
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            raise HTTPException(status_code=404, detail=f"Portal skill {skill_id} not found")
        _assert_can_refresh(skill, username, groups, agent_name)

    try:
        updated = await asyncio.get_event_loop().run_in_executor(
            None, lambda: refresh_skill_from_gitlab(skill_id=skill_id)
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error("Skill refresh failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Refresh failed: {exc}")

    with SessionLocal() as session:
        refreshed = get_portal_skill_by_id(session=session, skill_id=skill_id)
        data = SkillResponse.from_orm(refreshed, include_content=False).model_dump()

    return {"success": True, "data": data, "message": "Skill content refreshed from GitLab"}


@portal_skills_router.get(
    "/{skill_id}/files",
    summary="List all files in the skill's GitLab directory",
)
async def list_skill_files(skill_id: int, request: Request) -> dict:
    """
    Return every blob file inside the directory that contains the skill's SKILL.md.
    The directory is inferred from ``gitlab_file_path`` (everything before the last ``/``).
    """
    username = _get_username(request)
    groups = _get_groups(request)

    with SessionLocal() as session:
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            raise HTTPException(status_code=404, detail=f"Portal skill {skill_id} not found")
        if not _can_read_skill(skill, username, groups):
            raise HTTPException(status_code=403, detail="Access denied")

    try:
        files = await asyncio.get_event_loop().run_in_executor(
            None, lambda: list_skill_directory_files(skill_id)
        )
    except Exception as exc:
        logger.error("Failed to list files for skill %d: %s", skill_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Could not list files: {exc}")

    return {"success": True, "data": files}


@portal_skills_router.get(
    "/{skill_id}/files/content",
    summary="Get the content of a specific file in the skill's GitLab project",
)
async def get_skill_file_content(
    skill_id: int,
    file_path: Annotated[str, Query(description="Repository-relative path to the file")],
    request: Request,
) -> dict:
    """
    Fetch raw content of any file inside the skill's GitLab project directory.
    ``file_path`` must be a full repository-relative path
    (e.g. ``skills/math-test-skill/scripts/math_functions.py``).
    """
    username = _get_username(request)
    groups = _get_groups(request)

    with SessionLocal() as session:
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            raise HTTPException(status_code=404, detail=f"Portal skill {skill_id} not found")
        if not _can_read_skill(skill, username, groups):
            raise HTTPException(status_code=403, detail="Access denied")

    try:
        content = await asyncio.get_event_loop().run_in_executor(
            None, lambda: get_skill_file_content_from_gitlab(skill_id, file_path)
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.error(
            "Failed to fetch file '%s' for skill %d: %s", file_path, skill_id, exc, exc_info=True
        )
        raise HTTPException(status_code=500, detail=f"Could not fetch file: {exc}")

    return {"success": True, "data": {"path": file_path, "content": content}}


@portal_skills_router.delete(
    "/{skill_id}",
    summary="Soft-delete a portal skill",
)
async def delete_skill(skill_id: int, request: Request) -> dict:
    username = _get_username(request)
    agent_name = request.query_params.get("agent_name")
    groups = _get_groups(request)
    admin_tiles = set(get_user_admin_tiles(groups))

    with SessionLocal() as session:
        _assert_agent_skills_unlocked(session, username, agent_name)
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            raise HTTPException(status_code=404, detail=f"Portal skill {skill_id} not found")
        if not skill.tile_name or skill.tile_name not in admin_tiles:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Only tile admins of this skill's tile can delete this skill."
                ),
            )

        deleted = soft_delete_portal_skill(session=session, skill_id=skill_id)
        session.commit()

    if not deleted:
        raise HTTPException(status_code=404, detail=f"Portal skill {skill_id} not found")

    return {"success": True, "message": f"Portal skill {skill_id} deleted"}
