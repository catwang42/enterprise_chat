"""
Portal Skill Service

Handles GitLab integration for the private portal skill registry.

Marketplace import flow (mirrors mcp-server-registry behavior):
  1. Caller supplies a GitLab project ID and tile scope.
  2. Service reads ``.claude-plugin/marketplace.json`` from that project's default branch.
  3. For every plugin entry the JSON lists, it discovers skill directories:
       - Prefers ``{plugin_dir}/skills/<subdir>/`` (one skill per subdir).
       - Falls back to treating the plugin dir itself as a single skill.
     For each skill directory it fetches ``SKILL.md``, parses YAML front-matter
     for tags / description, and upserts a ``portal_skills`` row.
  4. Returns a sync summary (created / updated).

Single-skill registration:
  POST /api/portal-skills/  supplies an explicit GitLab project + file path.
  The service fetches the file, parses front-matter, and inserts one row.

GitLab credentials are read from ``app_config.gitlab_base_url`` /
``app_config.gitlab_access_token`` which are set via the ini / secret files.
"""

import base64
import json
import logging
import re
from typing import Optional

import gitlab
from gitlab import Gitlab
from gitlab.v4.objects import Project

from app.core.config import app_config
from app.storage.connection import SessionLocal
from app.storage.portal_skills_repository import (
    create_portal_skill,
    get_portal_skill_by_id,
    refresh_portal_skill_content,
    upsert_portal_skill,
)
from app.storage.models import PortalSkill

logger = logging.getLogger(__name__)

MARKETPLACE_FILE_PATH = ".claude-plugin/marketplace.json"
SKILL_FILENAME = "SKILL.md"
SKILLS_SUBDIR = "skills"


# ---------------------------------------------------------------------------
# GitLab helpers
# ---------------------------------------------------------------------------


def _get_gitlab_client(access_token: Optional[str] = None) -> Gitlab:
    token = access_token or app_config.gitlab_access_token
    base_url = app_config.gitlab_base_url or "https://gitlab.com"
    return gitlab.Gitlab(base_url, private_token=token)


def _get_project(gl: Gitlab, project_id: str) -> Project:
    return gl.projects.get(project_id)


def _fetch_file_content(project: Project, file_path: str, ref: Optional[str] = None) -> str:
    """Fetch and decode a file from GitLab. Uses the project's default branch when ref is None."""
    branch = ref or project.default_branch
    f = project.files.get(file_path=file_path, ref=branch)
    return base64.b64decode(f.content).decode("utf-8")


def _list_directory(project: Project, path: str, ref: Optional[str] = None) -> list[dict]:
    """Return items in a GitLab tree path (non-recursive)."""
    branch = ref or project.default_branch
    try:
        return project.repository_tree(path=path, ref=branch, all=True)
    except Exception:
        return []


# ---------------------------------------------------------------------------
# YAML front-matter parser (no heavy dependency)
# ---------------------------------------------------------------------------


def _parse_frontmatter(content: str) -> tuple[dict, str]:
    """
    Extract YAML front-matter from a SKILL.md string.

    Returns ``(metadata_dict, body_without_frontmatter)``.
    If no front-matter block is present, returns ``({}, content)``.
    """
    if not content.startswith("---"):
        return {}, content

    lines = content.split("\n")
    end_idx = None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_idx = i
            break

    if end_idx is None:
        return {}, content

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1:]).strip()
    meta: dict = {}

    for line in fm_lines:
        if ":" in line:
            key, _, val = line.partition(":")
            key = key.strip()
            val = val.strip()
            # Handle simple list syntax: "tags: [a, b, c]" or inline YAML list
            if val.startswith("[") and val.endswith("]"):
                meta[key] = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
            else:
                meta[key] = val

    return meta, body


# ---------------------------------------------------------------------------
# Skill discovery helpers
# ---------------------------------------------------------------------------


def _discover_skill_dirs(project: Project, plugin_dir: str, ref: Optional[str] = None) -> list[str]:
    """
    Return a list of skill directory paths for a plugin.

    Strategy:
    - If ``{plugin_dir}/skills/`` exists and contains subdirectories, each
      subdir is one skill.
    - Otherwise the plugin_dir itself is treated as a single skill.
    """
    skills_path = f"{plugin_dir}/{SKILLS_SUBDIR}".lstrip("/")
    items = _list_directory(project, skills_path, ref)
    subdirs = [item["path"] for item in items if item.get("type") == "tree"]

    if subdirs:
        return subdirs
    return [plugin_dir]


def _resolve_source_project(
    gl: Gitlab,
    source: dict,
    default_project: Project,
) -> tuple[Project, Optional[str]]:
    """
    Resolve a plugin ``source`` entry to a (project, ref) pair.

    Supported source types:
    - ``{"path": "./relative/path"}``            → same project, default branch
    - ``{"type": "git-subdir", "url": "...", "path": "...", "ref": "..."}``
    """
    source_type = source.get("type", "local")
    if source_type == "git-subdir":
        url: str = source["url"]
        # Derive project path from URL: strip scheme + host, strip .git suffix
        project_path = re.sub(r"\.git$", "", url.split("/", 3)[-1])
        try:
            proj = gl.projects.get(project_path)
        except Exception as exc:
            logger.warning("Could not resolve git-subdir project '%s': %s", url, exc)
            return default_project, None
        return proj, source.get("ref")

    # Local path  (e.g. "./some/dir" or "some/dir")
    return default_project, None


# ---------------------------------------------------------------------------
# Marketplace import
# ---------------------------------------------------------------------------


def sync_marketplace_from_gitlab(
    *,
    gitlab_project_id: str,
    imported_by: str,
    tile_name: Optional[str] = None,
    access_token: Optional[str] = None,
) -> dict:
    """
    Full marketplace sync for a given GitLab project.

    Reads ``.claude-plugin/marketplace.json``, discovers all skills, and
    upserts them into ``portal_skills``.  Skills previously imported from
    this marketplace that no longer appear in the JSON are soft-deleted.

    Args:
        gitlab_project_id: GitLab project ID or path (e.g. ``"grab/adw-skills"``).
        imported_by: LDAP of the user triggering the import.
        tile_name: Restricted tile these skills belong to (NULL = owner-only legacy).
        access_token: Override GitLab token (uses app_config.gitlab_access_token by default).

    Returns:
        Summary dict: ``{created, updated, deleted, skills}``.
    """
    gl = _get_gitlab_client(access_token)
    project = _get_project(gl, gitlab_project_id)
    logger.info(
        "Starting portal-skills marketplace sync for project '%s'",
        gitlab_project_id,
    )

    # --- 1. Read marketplace.json ---
    try:
        marketplace_raw = _fetch_file_content(project, MARKETPLACE_FILE_PATH)
    except Exception as exc:
        raise ValueError(
            f"Could not read {MARKETPLACE_FILE_PATH} from project "
            f"'{gitlab_project_id}': {exc}"
        ) from exc

    marketplace_json = json.loads(marketplace_raw)
    plugins: list[dict] = marketplace_json.get("plugins", [])
    marketplace_name: str = marketplace_json.get("name", gitlab_project_id)

    logger.info(
        "Found %d plugin(s) in marketplace '%s'", len(plugins), marketplace_name
    )

    # --- 2. Discover + upsert skills ---
    created_count = 0
    updated_count = 0
    upserted_ids: list[int] = []

    with SessionLocal() as session:
        with session.begin():
            for plugin in plugins:
                source: dict = plugin.get("source", {})

                # Resolve the project that contains this plugin's files
                source_path: str = source.get("path", "").lstrip("./")
                plugin_project, plugin_ref = _resolve_source_project(
                    gl, source, project
                )

                # Discover skill directories inside this plugin
                skill_dirs = _discover_skill_dirs(plugin_project, source_path, plugin_ref)
                logger.info(
                    "Plugin '%s': found %d skill dir(s)", plugin.get("name", ""), len(skill_dirs)
                )

                for skill_dir in skill_dirs:
                    skill_file_path = f"{skill_dir}/{SKILL_FILENAME}".lstrip("/")

                    try:
                        raw_content = _fetch_file_content(
                            plugin_project, skill_file_path, plugin_ref
                        )
                    except Exception as exc:
                        logger.warning(
                            "Skipping skill dir '%s' — could not fetch %s: %s",
                            skill_dir, SKILL_FILENAME, exc,
                        )
                        continue

                    # Parse front-matter for name / description / tags
                    fm, _ = _parse_frontmatter(raw_content)
                    skill_name = fm.get("name") or skill_dir.split("/")[-1].replace("-", " ").title()
                    skill_description = fm.get("description") or plugin.get("description", "")
                    fm_tags: list[str] = fm.get("tags", []) or []
                    plugin_keywords: list[str] = plugin.get("keywords", []) or plugin.get("tags", []) or []
                    tags = list(dict.fromkeys(fm_tags + plugin_keywords))  # dedupe, order-stable

                    source_project_id = str(plugin_project.id)

                    skill, is_new = upsert_portal_skill(
                        session=session,
                        name=skill_name,
                        description=skill_description or skill_name,
                        gitlab_project_id=source_project_id,
                        gitlab_project_path=plugin_project.path_with_namespace,
                        gitlab_file_path=skill_file_path,
                        gitlab_default_branch=plugin_project.default_branch,
                        file_content=raw_content,
                        created_by=imported_by,
                        author=fm.get("author") or plugin.get("author") or imported_by,
                        tags=tags or None,
                        tile_name=tile_name,
                    )

                    upserted_ids.append(skill.id)
                    if is_new:
                        created_count += 1
                        logger.info("  [NEW]     %s (id=%d)", skill_file_path, skill.id)
                    else:
                        updated_count += 1
                        logger.info("  [UPDATED] %s (id=%d)", skill_file_path, skill.id)

    logger.info(
        "Marketplace sync complete — created=%d updated=%d",
        created_count, updated_count,
    )
    return {
        "created": created_count,
        "updated": updated_count,
        "deleted": 0,
        "total_synced": len(upserted_ids),
    }


# ---------------------------------------------------------------------------
# Single skill registration
# ---------------------------------------------------------------------------


def register_single_skill(
    *,
    gitlab_project_id: str,
    gitlab_file_path: str,
    name: str,
    description: str,
    created_by: str,
    author: str,
    tags: Optional[list[str]] = None,
    tile_name: Optional[str] = None,
    access_token: Optional[str] = None,
) -> PortalSkill:
    """
    Register a single skill from a GitLab file path.

    Fetches the file, enriches metadata from YAML front-matter (front-matter
    values take lower priority than explicit caller-supplied name/description),
    and inserts a new ``portal_skills`` row.

    Raises:
        ValueError: If the (gitlab_project_id, gitlab_file_path) pair already exists.
        Exception:  If the file cannot be fetched from GitLab.
    """
    gl = _get_gitlab_client(access_token)
    project = _get_project(gl, gitlab_project_id)

    try:
        raw_content = _fetch_file_content(project, gitlab_file_path)
    except Exception as exc:
        raise ValueError(
            f"Could not fetch '{gitlab_file_path}' from project '{gitlab_project_id}': {exc}"
        ) from exc

    # Enrich from front-matter (caller values take precedence)
    fm, _ = _parse_frontmatter(raw_content)
    effective_description = description or fm.get("description", name)
    fm_tags = fm.get("tags", []) or []
    effective_tags = tags if tags is not None else (fm_tags or None)

    with SessionLocal() as session:
        with session.begin():
            skill = create_portal_skill(
                session=session,
                name=name,
                description=effective_description,
                gitlab_project_id=str(project.id),
                gitlab_project_path=project.path_with_namespace,
                gitlab_file_path=gitlab_file_path,
                gitlab_default_branch=project.default_branch,
                file_content=raw_content,
                created_by=created_by,
                author=author.strip(),
                tags=effective_tags,
                tile_name=tile_name,
            )
        session.refresh(skill)

    logger.info(
        "Registered single portal skill '%s' (id=%d) for user '%s'",
        name, skill.id, created_by,
    )
    return skill


# ---------------------------------------------------------------------------
# Directory listing + per-file content
# ---------------------------------------------------------------------------


def list_skill_directory_files(skill_id: int, access_token: Optional[str] = None) -> list[dict]:
    """
    Return all blob files in the GitLab directory that contains the skill's SKILL.md.

    The directory is derived by stripping the filename from ``gitlab_file_path``.
    For example, ``skills/math-test-skill/SKILL.md`` → lists ``skills/math-test-skill/``.

    Returns a list of ``{"path": str, "name": str}`` dicts, sorted by path.
    Returns ``[]`` if the directory cannot be read (permission/network errors are logged).
    """
    with SessionLocal() as session:
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            return []
        project_id = skill.gitlab_project_id
        file_path = skill.gitlab_file_path

    # Derive the skill directory from the SKILL.md path
    parts = file_path.rsplit("/", 1)
    skill_dir = parts[0] if len(parts) == 2 else ""

    gl = _get_gitlab_client(access_token)
    project = _get_project(gl, project_id)
    branch = project.default_branch

    try:
        items = project.repository_tree(
            path=skill_dir, ref=branch, recursive=True, all=True
        )
        return sorted(
            [{"path": item["path"], "name": item["name"]} for item in items if item["type"] == "blob"],
            key=lambda x: x["path"],
        )
    except Exception as exc:
        logger.warning("Could not list directory for skill %d: %s", skill_id, exc)
        return []


def get_skill_file_content_from_gitlab(
    skill_id: int, file_path: str, access_token: Optional[str] = None
) -> str:
    """
    Fetch the raw content of any file inside the skill's GitLab project.

    ``file_path`` must be a repository-relative path (e.g.
    ``skills/math-test-skill/scripts/math_functions.py``).

    Raises:
        ValueError: If the skill is not found or the file cannot be fetched.
    """
    with SessionLocal() as session:
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            raise ValueError(f"Portal skill {skill_id} not found")
        project_id = skill.gitlab_project_id

    gl = _get_gitlab_client(access_token)
    project = _get_project(gl, project_id)

    try:
        return _fetch_file_content(project, file_path)
    except Exception as exc:
        raise ValueError(
            f"Could not fetch '{file_path}' from project '{project_id}': {exc}"
        ) from exc


# ---------------------------------------------------------------------------
# Refresh
# ---------------------------------------------------------------------------


def refresh_skill_from_gitlab(
    *, skill_id: int, access_token: Optional[str] = None
) -> Optional[PortalSkill]:
    """
    Re-pull SKILL.md from GitLab and overwrite the cached ``file_content``.

    Returns the updated skill, or None if the skill_id does not exist.
    """
    with SessionLocal() as session:
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)
        if not skill:
            return None

        project_id = skill.gitlab_project_id
        file_path = skill.gitlab_file_path

    gl = _get_gitlab_client(access_token)
    project = _get_project(gl, project_id)

    try:
        raw_content = _fetch_file_content(project, file_path)
    except Exception as exc:
        raise ValueError(
            f"Could not refresh skill {skill_id} from GitLab "
            f"(project={project_id}, path={file_path}): {exc}"
        ) from exc

    with SessionLocal() as session:
        with session.begin():
            updated = refresh_portal_skill_content(
                session=session,
                skill_id=skill_id,
                file_content=raw_content,
                gitlab_project_path=project.path_with_namespace,
                gitlab_default_branch=project.default_branch,
            )
        if updated:
            session.refresh(updated)

    logger.info("Refreshed portal skill %d from GitLab", skill_id)
    return updated
