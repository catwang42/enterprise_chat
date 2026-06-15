"""
Load Skill Tool

This tool enables Claude to load skill instructions on-demand using progressive disclosure.
Following Anthropic's Agent Skills architecture, skills are loaded in stages:

Level 1 (Metadata): Pre-loaded at startup - skill name and description only
Level 2 (Instructions): Loaded via this tool when skill is relevant - full content
Level 3 (Resources): load_skill_file / execute_skill_script - supporting docs and scripts

This tool is automatically available when user has selected skills, allowing Claude
to load full skill instructions only when needed for the current task.
"""

import logging
from typing import Optional

from langchain_core.tools import ToolException

from app.services.mcp_registry_service import (
    MCPRegistryService,
    MCPRegistryError,
    MCPRegistryNotFoundError,
    get_mcp_registry_service,
)

logger = logging.getLogger(__name__)

PORTAL_SKILL_PREFIX = "portal:"


async def _load_portal_skill_content(skill_id_str: str) -> str:
    """
    Fetch content for a portal (private) skill directly from the DB.

    ``skill_id_str`` is the raw numeric part after stripping the "portal:" prefix.
    """
    from app.storage.connection import SessionLocal
    from app.storage.portal_skills_repository import get_portal_skill_by_id

    try:
        skill_id = int(skill_id_str)
    except ValueError:
        return f"Error: Invalid portal skill ID '{skill_id_str}' — expected an integer."

    with SessionLocal() as session:
        skill = get_portal_skill_by_id(session=session, skill_id=skill_id)

    if not skill:
        return f"Error: Portal skill with ID '{skill_id}' does not exist or has been deleted."

    content = skill.file_content or ""

    # Strip YAML front-matter if present
    if content.startswith("---"):
        lines = content.split("\n")
        end_idx = 1
        for i, line in enumerate(lines[1:], start=1):
            if line.strip() == "---":
                end_idx = i + 1
                break
        content = "\n".join(lines[end_idx:]).strip()

    if not content:
        return f"Error: Portal skill '{skill.name}' (ID: {skill_id}) exists but has no instruction content."

    logger.info(
        "Loaded portal skill '%s' (id=%d, %d chars)", skill.name, skill_id, len(content)
    )
    return f"# {skill.name}\n\n{content}\n\n---\n**Note**: Apply these instructions to the current task as relevant.\n"


async def load_skill_content(skill_id: str) -> str:
    """
    Load full instruction content for a specific skill.
    
    **Progressive Disclosure**: This tool implements Level 2 loading in the skills architecture.
    The agent's system prompt contains only skill metadata (Level 1). When you determine a skill
    is relevant to the current task, invoke this tool to load its complete instructions.
    
    **When to use this tool**:
    - User's query matches a skill's description
    - You need specific guidance that a skill provides
    - Task requires domain expertise that a skill offers
    
    **Tool behavior**:
    - Fetches full skill instructions from the MCP Registry
    - Returns formatted content ready for immediate use
    - Caches results for efficiency
    - Handles errors gracefully
    
    Args:
        skill_id: The unique identifier of the skill to load (e.g., "113")
    
    Returns:
        str: Complete skill instructions formatted and ready to apply.
             On error, returns an error message explaining what went wrong.
    
    Examples:
        >>> # User asks about GMV analysis
        >>> content = await load_skill_content("113")  # Load GMV Analysis Skill
        >>> # Now apply the instructions from content to answer the query
        
        >>> # User needs help with a task that doesn't match any skill
        >>> # Don't invoke this tool - proceed with your base capabilities
    """
    try:
        logger.info(f"🎯 Agent requested skill content for ID: {skill_id}")

        # --- Portal (private) skill ---
        if skill_id.startswith(PORTAL_SKILL_PREFIX):
            raw_id = skill_id[len(PORTAL_SKILL_PREFIX):]
            return await _load_portal_skill_content(raw_id)

        # --- Public registry skill ---
        # Get the registry service
        registry_service = get_mcp_registry_service()
        
        # Fetch skill content (cached if available)
        skill = await registry_service.get_skill(skill_id, use_cache=True)
        
        # Extract the actual instruction content
        content = skill.content or ""
        
        # Remove YAML frontmatter if present (common in skill files)
        if content.startswith("---"):
            lines = content.split("\n")
            end_idx = 1
            for i, line in enumerate(lines[1:], start=1):
                if line.strip() == "---":
                    end_idx = i + 1
                    break
            content = "\n".join(lines[end_idx:]).strip()
        
        if not content:
            logger.warning(f"Skill {skill_id} ({skill.name}) has no content")
            return f"Error: Skill '{skill.name}' (ID: {skill_id}) exists but has no instruction content."
        
        logger.info(
            f"✅ Successfully loaded skill: {skill.name} (ID: {skill_id}, "
            f"{len(content)} chars, ~{len(content)//4} tokens)"
        )
        
        # Format the content for agent consumption
        formatted_content = f"# {skill.name}\n\n{content}\n\n"
        formatted_content += "---\n**Note**: Apply these instructions to the current task as relevant.\n"
        
        return formatted_content
        
    except MCPRegistryNotFoundError:
        error_msg = f"Error: Skill with ID '{skill_id}' does not exist in the registry."
        logger.error(f"❌ {error_msg}")
        return error_msg
        
    except MCPRegistryError as e:
        error_msg = f"Error: Failed to load skill '{skill_id}' from registry: {e}"
        logger.error(f"❌ {error_msg}")
        return error_msg
        
    except Exception as e:
        error_msg = f"Error: Unexpected error loading skill '{skill_id}': {e}"
        logger.error(f"❌ {error_msg}", exc_info=True)
        return error_msg


# Tool metadata for LangChain
load_skill_content.__name__ = "load_skill_content"
load_skill_content.__doc__ = """Load full instruction content for a specific skill.

Use this tool when you need detailed guidance from a skill that matches the user's query.
The system prompt contains skill metadata (name, description). When a skill is relevant,
invoke this tool with the skill_id to load its complete instructions.

Args:
    skill_id: The unique identifier of the skill (e.g., "113" for GMV Analysis)

Returns:
    Complete skill instructions ready to apply to the current task
"""
