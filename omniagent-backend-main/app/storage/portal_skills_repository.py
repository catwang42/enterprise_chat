"""
Portal Skills Repository

CRUD + permission-filtered queries for the ``portal_skills`` table.
All public query functions are synchronous (called from async routes via
``run_in_executor`` or directly from sync contexts where needed).

Permission model
----------------
- ``tile_name = NULL``    → legacy skill; visible only to owner (``created_by``)
- ``tile_name = <name>``  → visible to users whose OIDC groups grant access to
                            that tile (admin OR user role) — zero extra config
- A user's own skills (``created_by == username``) are always visible.
- Only tile admins may register / modify skills for a tile.
"""

import logging
from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.storage.models import PortalSkill

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Write helpers
# ---------------------------------------------------------------------------


def create_portal_skill(
    *,
    session: Session,
    name: str,
    description: str,
    gitlab_project_id: str,
    gitlab_file_path: str,
    file_content: str,
    created_by: str,
    gitlab_project_path: Optional[str] = None,
    gitlab_default_branch: Optional[str] = None,
    author: str,
    tags: Optional[list[str]] = None,
    tile_name: Optional[str] = None,
) -> PortalSkill:
    """Insert a new portal skill row.  Raises ``ValueError`` on duplicate."""
    existing = (
        session.query(PortalSkill)
        .filter_by(
            gitlab_file_path=gitlab_file_path,
            gitlab_project_id=gitlab_project_id,
        )
        .first()
    )
    if existing:
        raise ValueError(
            f"A portal skill already exists for "
            f"{gitlab_project_id}/{gitlab_file_path} (id={existing.id})"
        )

    skill = PortalSkill(
        name=name,
        description=description,
        gitlab_project_id=gitlab_project_id,
        gitlab_project_path=gitlab_project_path,
        gitlab_file_path=gitlab_file_path,
        gitlab_default_branch=gitlab_default_branch,
        file_content=file_content,
        created_by=created_by,
        author=author,
        tags=tags,
        tile_name=tile_name,
    )
    session.add(skill)
    session.flush()
    session.refresh(skill)
    return skill


def upsert_portal_skill(
    *,
    session: Session,
    name: str,
    description: str,
    gitlab_project_id: str,
    gitlab_file_path: str,
    file_content: str,
    created_by: str,
    gitlab_project_path: Optional[str] = None,
    gitlab_default_branch: Optional[str] = None,
    author: str,
    tags: Optional[list[str]] = None,
    tile_name: Optional[str] = None,
) -> tuple[PortalSkill, bool]:
    """
    Insert or update a portal skill by (gitlab_file_path, gitlab_project_id).

    Returns ``(skill, created)`` where ``created`` is True when a new row was inserted.
    Preserves existing ``tile_name`` on update unless a new value is supplied.
    """
    existing = (
        session.query(PortalSkill)
        .filter_by(
            gitlab_file_path=gitlab_file_path,
            gitlab_project_id=gitlab_project_id,
        )
        .first()
    )

    if existing:
        existing.name = name
        existing.description = description
        existing.file_content = file_content
        existing.author = author
        existing.tags = tags if tags is not None else existing.tags
        existing.gitlab_project_path = gitlab_project_path or existing.gitlab_project_path
        existing.gitlab_default_branch = gitlab_default_branch or existing.gitlab_default_branch
        if tile_name is not None:
            existing.tile_name = tile_name
        existing.status = "active"
        existing.updated_at = datetime.utcnow()
        session.flush()
        return existing, False

    skill = PortalSkill(
        name=name,
        description=description,
        gitlab_project_id=gitlab_project_id,
        gitlab_project_path=gitlab_project_path,
        gitlab_file_path=gitlab_file_path,
        gitlab_default_branch=gitlab_default_branch,
        file_content=file_content,
        created_by=created_by,
        author=author,
        tags=tags,
        tile_name=tile_name,
    )
    session.add(skill)
    session.flush()
    session.refresh(skill)
    return skill, True


def update_portal_skill(
    *,
    session: Session,
    skill_id: int,
    name: Optional[str] = None,
    description: Optional[str] = None,
    author: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> Optional[PortalSkill]:
    """Partial update of editable metadata fields."""
    skill = session.query(PortalSkill).filter_by(id=skill_id, status="active").first()
    if not skill:
        return None
    if name is not None:
        skill.name = name
    if description is not None:
        skill.description = description
    if author is not None:
        skill.author = author
    if tags is not None:
        skill.tags = tags
    skill.updated_at = datetime.utcnow()
    session.flush()
    return skill


def refresh_portal_skill_content(
    *,
    session: Session,
    skill_id: int,
    file_content: str,
    gitlab_project_path: Optional[str] = None,
    gitlab_default_branch: Optional[str] = None,
) -> Optional[PortalSkill]:
    """Overwrite cached file_content and GitLab metadata after re-pulling from GitLab."""
    skill = session.query(PortalSkill).filter_by(id=skill_id, status="active").first()
    if not skill:
        return None
    skill.file_content = file_content
    if gitlab_project_path:
        skill.gitlab_project_path = gitlab_project_path
    if gitlab_default_branch:
        skill.gitlab_default_branch = gitlab_default_branch
    skill.updated_at = datetime.utcnow()
    session.flush()
    return skill


def soft_delete_portal_skill(*, session: Session, skill_id: int) -> bool:
    """Soft-delete by setting status='deleted'. Returns True if a row was found."""
    skill = session.query(PortalSkill).filter_by(id=skill_id, status="active").first()
    if not skill:
        return False
    skill.status = "deleted"
    skill.updated_at = datetime.utcnow()
    session.flush()
    return True


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------


def get_portal_skill_by_id(
    *, session: Session, skill_id: int
) -> Optional[PortalSkill]:
    """Fetch a single active skill by PK (no permission filtering)."""
    return session.query(PortalSkill).filter_by(id=skill_id, status="active").first()


def get_accessible_portal_skills(
    *,
    session: Session,
    username: str,
    accessible_tiles: Optional[list[str]] = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[PortalSkill], int]:
    """
    Return (skills, total_count) visible to ``username``.

    Visibility rules:
    1. ``tile_name IN accessible_tiles``      (user has an OIDC role for that tile)

    Skills with ``tile_name = NULL`` are hidden from all users.
    """
    q = session.query(PortalSkill).filter(PortalSkill.status == "active")

    if not accessible_tiles:
        return [], 0

    q = q.filter(PortalSkill.tile_name.in_(accessible_tiles))

    total = q.with_entities(func.count()).scalar()
    skills = q.order_by(PortalSkill.created_at.desc()).offset(offset).limit(limit).all()
    return skills, total


def get_portal_skills_by_ids(
    *, session: Session, skill_ids: list[int]
) -> list[PortalSkill]:
    """Bulk fetch active skills by PK list (used by the agent tool loader)."""
    if not skill_ids:
        return []
    return (
        session.query(PortalSkill)
        .filter(PortalSkill.id.in_(skill_ids), PortalSkill.status == "active")
        .all()
    )
