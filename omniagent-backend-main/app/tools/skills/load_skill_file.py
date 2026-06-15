"""
Load Skill File Tool — Level 3 Supporting Files

Implements Level 3 of the progressive disclosure architecture:

  Level 1 — Metadata in system prompt (skills catalog)
  Level 2 — load_skill_content(): full SKILL.md instructions
  Level 3 — load_skill_file(): supporting reference/example files (this module)
             execute_skill_script(): bundled utility scripts

Skills may bundle additional files alongside their SKILL.md:
  * reference.md  — detailed API docs / data dictionary
  * examples.md   — worked query examples
  * scripts/*.py  — helper scripts (executed via execute_skill_script)

The agent learns which files are available from the skills catalog in the
system prompt and loads them only when needed.
"""

import logging
from pathlib import PurePosixPath
from typing import Optional

from app.services.mcp_registry_service import (
    MCPRegistryError,
    MCPRegistryNotFoundError,
    get_mcp_registry_service,
)
from app.tools.skills.dependency_manager import check_requirements

logger = logging.getLogger(__name__)

# File types that are safe to return as plain text to the agent
_TEXT_EXTENSIONS = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".sql", ".toml",
}

# Script extensions — signal the agent to use execute_skill_script instead
_SCRIPT_EXTENSIONS = {".py", ".sh", ".bash"}


async def load_skill_file(skill_id: str, filename: str) -> str:
    """
    Load a supporting file (reference.md, examples.md, etc.) bundled with a skill.

    This is **Level 3** of the skills progressive disclosure architecture.
    Use it when:
    - You have already loaded a skill via ``load_skill_content`` and its
      instructions reference additional files (e.g. "see reference.md").
    - You need more detailed documentation, a data dictionary, or worked
      examples that are too large to include in the skill's main content.

    **Do NOT use this tool for scripts** (files ending in ``.py`` or ``.sh``).
    For scripts, use ``execute_skill_script`` instead.

    Args:
        skill_id: The unique identifier of the skill (e.g. ``"113"``).
        filename: Relative filename to load, e.g. ``"reference.md"`` or
                  ``"examples.md"``.  Must not start with ``/``.

    Returns:
        The file contents formatted for agent consumption, or an error message
        explaining what went wrong.

    Examples:
        >>> # After loading skill 113, its instructions say "see reference.md"
        >>> content = await load_skill_file("113", "reference.md")
        >>> # Now apply the detailed guidance from content
    """
    if not skill_id or not filename:
        return "Error: Both skill_id and filename are required."

    # Guard: redirect script requests
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix in _SCRIPT_EXTENSIONS:
        return (
            f"'{filename}' is a script file.  "
            "Use the `execute_skill_script` tool to run it instead of loading it as text."
        )

    if filename.startswith("/") or ".." in filename:
        return "Error: filename must be a relative path without '..' components."

    logger.info(f"📄 Loading supporting file '{filename}' for skill {skill_id}")

    try:
        registry_service = get_mcp_registry_service()

        content = await registry_service.get_skill_file(
            skill_id, filename, use_cache=True
        )

        if content is None:
            # Registry does not expose this file — try fetching the skill and
            # looking for the file in the embedded supporting_files list.
            skill = await registry_service.get_skill(skill_id, use_cache=True)
            for sf in skill.supporting_files:
                if sf.filename == filename and sf.content:
                    content = sf.content
                    break

        if not content:
            return (
                f"Error: Supporting file '{filename}' is not available for skill {skill_id}. "
                "The registry may not yet expose this file, or the filename may be incorrect."
            )

        logger.info(
            f"✅ Loaded '{filename}' for skill {skill_id} ({len(content)} chars)"
        )

        # Check requirements.txt files so the agent can report dependency status
        if filename == "requirements.txt" or filename.endswith("/requirements.txt"):
            dep_report = check_requirements(content)
            header = f"# Requirements for skill {skill_id}\n\n"
            header += f"**Dependency check:**\n{dep_report['report']}\n\n"
            if not dep_report["all_satisfied"]:
                header += (
                    "⚠️  Some dependencies are missing or have version conflicts.  "
                    "Inform the user before executing any scripts from this skill.\n\n"
                )
            return header + "```\n" + content + "\n```"

        return (
            f"# {filename} (skill: {skill_id})\n\n"
            + content
            + "\n\n---\n*Apply this reference material to the current task as relevant.*\n"
        )

    except MCPRegistryNotFoundError:
        error = f"Error: Skill '{skill_id}' does not exist in the registry."
        logger.error(f"❌ {error}")
        return error

    except MCPRegistryError as exc:
        error = f"Error: Registry error while loading '{filename}' for skill {skill_id}: {exc}"
        logger.error(f"❌ {error}")
        return error

    except Exception as exc:
        error = f"Error: Unexpected error loading '{filename}' for skill {skill_id}: {exc}"
        logger.error(f"❌ {error}", exc_info=True)
        return error
