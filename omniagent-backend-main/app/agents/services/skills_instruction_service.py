"""
Skills Instruction Service

This service handles loading and formatting skill instructions from the MCP Skills Registry.
It provides a clean interface to fetch skills by ID and format them for agent consumption.

Architecture:
- Follows single responsibility principle (only handles skill instruction loading)
- Loosely coupled from other services via dependency injection
- Comprehensive error handling and logging
- Supports flexible skill loading (individual, multiple, or none)
"""

import logging
from typing import List, Optional

from app.services.mcp_registry_service import (
    MCPRegistryService,
    MCPRegistryError,
    MCPRegistryConnectionError,
    MCPRegistryNotFoundError,
    MCPRegistryTimeoutError,
    get_mcp_registry_service,
)

logger = logging.getLogger(__name__)
PORTAL_SKILL_PREFIX = "portal:"


class SkillsInstructionService:
    """
    Service for loading and formatting skill instructions for agent prompts.
    
    This service:
    - Fetches skill content from MCP Registry by ID
    - Formats skills into a consistent instruction format
    - Combines multiple skills into a single instruction block
    - Handles errors gracefully without breaking agent initialization
    - Provides detailed logging for debugging and monitoring
    
    Design Principles:
    - Dependency injection for MCP Registry Service
    - Fail-safe: Returns empty string on errors (agent still works without skills)
    - Modular: Each skill is loaded independently
    - Flexible: Supports 0, 1, or many skills
    """
    
    def __init__(self, registry_service: Optional[MCPRegistryService] = None):
        """
        Initialize the Skills Instruction Service.
        
        Args:
            registry_service: Optional MCPRegistryService instance.
                            If None, uses the global singleton.
        """
        self.registry_service = registry_service or get_mcp_registry_service()
        logger.debug("Initialized SkillsInstructionService")
    
    async def load_skills_instructions(
        self,
        skill_ids: Optional[List[str]],
        username: Optional[str] = None,
        metadata_only: bool = False
    ) -> str:
        """
        Load and format skill instructions for multiple skills.
        
        This is the main entry point for loading skills into agent instructions.
        Supports two modes:
        
        1. **Metadata-only mode** (metadata_only=True): Progressive disclosure
           - Loads only skill names and descriptions (~100 tokens per skill)
           - Agent uses load_skill_content tool to fetch full instructions on-demand
           - Follows Anthropic's Agent Skills Level 1 architecture
        
        2. **Full content mode** (metadata_only=False): Immediate loading
           - Loads complete skill instructions at startup
           - All content available immediately in context
           - Higher token cost but no additional tool calls needed
        
        Args:
            skill_ids: List of skill IDs to load. Can be None or empty list.
            username: Optional username for logging context
            metadata_only: If True, only load metadata (default: False for backward compatibility)
            
        Returns:
            Formatted skill instructions string, or empty string if:
            - skill_ids is None or empty
            - All skills fail to load (full mode only)
            - Service encounters errors
            
        Examples:
            >>> service = SkillsInstructionService()
            >>> # Progressive disclosure (metadata only)
            >>> instructions = await service.load_skills_instructions(["113"], metadata_only=True)
            >>> # Returns: "Available Skills:\n- GMV Analysis (ID: 113): Use for GMV/MTU queries..."
            
            >>> # Full content (traditional)
            >>> instructions = await service.load_skills_instructions(["113"], metadata_only=False)
            >>> # Returns: "# SPECIALIZED SKILLS\n[full content]..."
        """
        # Handle empty or None skill_ids gracefully
        if not skill_ids:
            logger.debug(f"No skills requested for user: {username or 'anonymous'}")
            return ""
        
        mode_label = "METADATA-ONLY (Progressive Disclosure)" if metadata_only else "FULL CONTENT"
        logger.info("="*80)
        logger.info(f"🎯 SKILLS LOADING INITIATED - {mode_label}")
        logger.info(f"   User: {username or 'anonymous'}")
        logger.info(f"   Requested Skills: {skill_ids}")
        logger.info(f"   Total Count: {len(skill_ids)}")
        logger.info("="*80)
        
        # METADATA-ONLY MODE: Progressive Disclosure (Level 1)
        if metadata_only:
            return await self._load_skills_metadata(skill_ids, username)
        
        # FULL CONTENT MODE: Traditional loading (Level 2 loaded immediately)
        loaded_skills = []
        failed_skills = []
        
        # Load each skill independently (fail-safe approach)
        for skill_id in skill_ids:
            try:
                skill_content = await self._load_single_skill(skill_id, username)
                if skill_content:
                    loaded_skills.append(skill_content)
                    logger.info(f"   ✅ Skill {skill_id}: LOADED ({len(skill_content)} chars)")
                else:
                    failed_skills.append(skill_id)
                    logger.warning(f"   ⚠️ Skill {skill_id}: EMPTY CONTENT")
                    
            except MCPRegistryNotFoundError:
                failed_skills.append(skill_id)
                logger.error(f"   ❌ Skill {skill_id}: NOT FOUND in registry")
                
            except MCPRegistryConnectionError as e:
                failed_skills.append(skill_id)
                logger.error(f"   ❌ Skill {skill_id}: CONNECTION ERROR - {e}")
                
            except MCPRegistryTimeoutError as e:
                failed_skills.append(skill_id)
                logger.error(f"   ❌ Skill {skill_id}: TIMEOUT - {e}")
                
            except MCPRegistryError as e:
                failed_skills.append(skill_id)
                logger.error(f"   ❌ Skill {skill_id}: REGISTRY ERROR - {e}")
                
            except Exception as e:
                failed_skills.append(skill_id)
                logger.error(
                    f"   ❌ Skill {skill_id}: UNEXPECTED ERROR - {e}",
                    exc_info=True
                )
        
        # Log summary
        logger.info("-"*80)
        if loaded_skills:
            logger.info(
                f"📊 SKILLS LOADING SUMMARY:"
            )
            logger.info(f"   ✅ Successfully loaded: {len(loaded_skills)} skill(s)")
            logger.info(f"   ❌ Failed to load: {len(failed_skills)} skill(s)")
            if failed_skills:
                logger.info(f"   Failed skill IDs: {failed_skills}")
            total_chars = sum(len(s) for s in loaded_skills)
            logger.info(f"   📏 Total skills content size: {total_chars} characters (~{total_chars//4} tokens)")
        else:
            logger.warning(
                f"⚠️ NO SKILLS LOADED for user '{username or 'anonymous'}'"
            )
            logger.warning(f"   Requested: {len(skill_ids)}, Failed: {len(failed_skills)}")
        logger.info("="*80)
        
        # Return empty string if no skills loaded (fail-safe)
        if not loaded_skills:
            return ""
        
        # Format and combine all loaded skills
        return self._format_skills_section(loaded_skills)
    
    async def _load_skills_metadata(
        self,
        skill_ids: List[str],
        username: Optional[str] = None
    ) -> str:
        """
        Load only metadata (Level 1) for skills using progressive disclosure.

        This method fetches minimal information (name, description, supporting
        files list) for each skill, consuming ~100–150 tokens per skill instead
        of ~2000+ for full content.

        The agent receives:
        - Skill ID for tool invocation
        - Name for reference
        - Description indicating when to use the skill
        - List of supporting files available (Level 3 catalogue)

        Args:
            skill_ids: List of skill IDs to load metadata for
            username: Optional username for logging

        Returns:
            Formatted metadata section with skill catalog and usage guidance
        """
        skill_metadata_list = []
        failed_skills = []

        # Load metadata for each skill
        for skill_id in skill_ids:
            try:
                if skill_id.startswith(PORTAL_SKILL_PREFIX):
                    # Private portal skill metadata from local DB
                    from app.storage.connection import SessionLocal
                    from app.storage.portal_skills_repository import get_portal_skill_by_id

                    raw_id = skill_id[len(PORTAL_SKILL_PREFIX):]
                    try:
                        numeric_id = int(raw_id)
                    except ValueError:
                        raise MCPRegistryNotFoundError(f"Invalid portal skill id '{skill_id}'")

                    with SessionLocal() as session:
                        portal_skill = get_portal_skill_by_id(session=session, skill_id=numeric_id)

                    if not portal_skill:
                        raise MCPRegistryNotFoundError(f"Portal skill '{skill_id}' not found")

                    skill_metadata_list.append({
                        "id": skill_id,
                        "name": portal_skill.name,
                        "description": portal_skill.description or "No description available",
                        "supporting_files": [],
                        "has_requirements": False,
                    })

                    logger.info(f"   ✅ Skill {skill_id}: METADATA LOADED - {portal_skill.name}")
                else:
                    skill = await self.registry_service.get_skill(skill_id, use_cache=True)

                    skill_metadata_list.append({
                        "id": skill_id,
                        "name": skill.name,
                        "description": skill.description or "No description available",
                        # Level 3: carry supporting-file names so the agent knows what's available
                        "supporting_files": [sf.filename for sf in (skill.supporting_files or [])],
                        "has_requirements": bool(skill.requirements),
                    })

                    logger.info(f"   ✅ Skill {skill_id}: METADATA LOADED - {skill.name}")

            except Exception as e:
                failed_skills.append(skill_id)
                logger.error(f"   ❌ Skill {skill_id}: METADATA LOAD FAILED - {e}")

        # Log summary
        logger.info("-" * 80)
        logger.info("📊 METADATA LOADING SUMMARY:")
        logger.info(f"   ✅ Successfully loaded: {len(skill_metadata_list)} skill(s)")
        logger.info(f"   ❌ Failed to load: {len(failed_skills)} skill(s)")
        if failed_skills:
            logger.info(f"   Failed skill IDs: {failed_skills}")
        logger.info("=" * 80)

        if not skill_metadata_list:
            return ""

        # Format metadata into compact skill catalog
        return self._format_skills_metadata(skill_metadata_list)
    
    async def _load_single_skill(
        self,
        skill_id: str,
        username: Optional[str] = None
    ) -> Optional[str]:
        """
        Load content for a single skill from the registry.
        
        Args:
            skill_id: The skill ID to load
            username: Optional username for logging
            
        Returns:
            Skill content string, or None if content is empty
            
        Raises:
            MCPRegistryError: If skill loading fails
        """
        logger.debug(f"Fetching skill content for ID: {skill_id}")

        if skill_id.startswith(PORTAL_SKILL_PREFIX):
            from app.storage.connection import SessionLocal
            from app.storage.portal_skills_repository import get_portal_skill_by_id

            raw_id = skill_id[len(PORTAL_SKILL_PREFIX):]
            try:
                numeric_id = int(raw_id)
            except ValueError:
                raise MCPRegistryNotFoundError(f"Invalid portal skill id '{skill_id}'")

            with SessionLocal() as session:
                portal_skill = get_portal_skill_by_id(session=session, skill_id=numeric_id)

            if not portal_skill:
                raise MCPRegistryNotFoundError(f"Portal skill '{skill_id}' not found")

            content = self._strip_frontmatter(portal_skill.file_content or "")
            skill_name = portal_skill.name
            skill_author = portal_skill.author
            skill_tags = portal_skill.tags
        else:
            # Fetch skill from registry (with caching)
            skill = await self.registry_service.get_skill(skill_id, use_cache=True)

            # Extract content from skill
            content = self._extract_skill_content(skill)
            skill_name = skill.name
            skill_author = skill.author
            skill_tags = skill.tags
        
        if not content:
            logger.warning(f"Skill {skill_id} ({skill_name}) has no content")
            return None
        
        # Log skill details for debugging
        logger.debug(
            f"Loaded skill: {skill_name} (ID: {skill_id}, "
            f"author: {skill_author}, "
            f"tags: {skill_tags}, "
            f"content length: {len(content)} chars)"
        )
        
        return content

    def _strip_frontmatter(self, content: str) -> str:
        """Strip YAML frontmatter from markdown content if present."""
        value = (content or "").strip()
        if value.startswith("---"):
            lines = value.split("\n")
            end_idx = 1
            for i, line in enumerate(lines[1:], start=1):
                if line.strip() == "---":
                    end_idx = i + 1
                    break
            value = "\n".join(lines[end_idx:]).strip()
        return value
    
    def _extract_skill_content(self, skill) -> str:
        """
        Extract the actual skill content from the skill object.

        Args:
            skill: SkillContent object from registry

        Returns:
            Cleaned content string (YAML frontmatter stripped if present)
        """
        return self._strip_frontmatter(skill.content or "")
    
    def _format_skills_metadata(self, skills_metadata: List[dict]) -> str:
        """
        Format skill metadata into a compact catalog for progressive disclosure (Level 1).

        Creates a lightweight skill reference that tells the agent:
        - What skills are available and when to use them
        - How to load full instructions (Level 2 — ``load_skill_content``)
        - What supporting files exist and how to access them (Level 3 — ``load_skill_file`` /
          ``execute_skill_script``)

        Args:
            skills_metadata: List of dicts with keys: id, name, description,
                             supporting_files (list[str]), has_requirements (bool).

        Returns:
            Formatted metadata catalog (~150 tokens per skill).
        """
        if not skills_metadata:
            return ""

        # Header
        catalog = "# 🎯 AVAILABLE SKILLS\n\n"
        catalog += (
            "You have access to specialized skills loaded progressively.  "
            "Load a skill when the user's query matches its purpose.\n\n"
        )
        catalog += "## Skills Catalog\n\n"

        for skill in skills_metadata:
            sid = skill["id"]
            catalog += f"**{skill['name']}** (ID: `{sid}`)\n"
            catalog += f"- *When to use*: {skill['description']}\n"
            catalog += f"- *Load instructions (Level 2)*: `load_skill_content(skill_id=\"{sid}\")`\n"

            # Level 3 — supporting files
            supporting_files: List[str] = skill.get("supporting_files", [])
            if supporting_files:
                # Separate doc files from scripts; exclude requirements.txt from docs
                # (it is shown separately under the Dependencies line below)
                doc_files = [
                    f for f in supporting_files
                    if not f.endswith((".py", ".sh", ".bash"))
                    and f != "requirements.txt"
                    and not f.endswith("/requirements.txt")
                ]
                scripts = [f for f in supporting_files if f.endswith((".py", ".sh", ".bash"))]

                if doc_files:
                    files_str = ", ".join(f'`"{f}"`' for f in doc_files)
                    catalog += (
                        f"- *Supporting docs (Level 3)*: "
                        f"`load_skill_file(skill_id=\"{sid}\", filename=…)` → {files_str}\n"
                    )
                if scripts:
                    scripts_str = ", ".join(f'`"{s}"`' for s in scripts)
                    catalog += (
                        f"- *Runnable scripts (Level 3)*: "
                        f"`execute_skill_script(skill_id=\"{sid}\", script_name=…)` → {scripts_str}\n"
                    )
                if skill.get("has_requirements"):
                    catalog += (
                        f"- *Dependencies*: "
                        f"`load_skill_file(skill_id=\"{sid}\", filename=\"requirements.txt\")` "
                        "to inspect package requirements before running scripts\n"
                    )

            catalog += "\n"

        # Usage guidance
        catalog += "---\n\n"
        catalog += "**Progressive Disclosure Protocol**:\n"
        catalog += (
            "1. **Evaluate relevance** — check if the query matches a skill's purpose.\n"
            "2. **Load instructions (Level 2)** — `load_skill_content(skill_id=\"…\")` "
            "for the full SKILL.md guidance.\n"
            "3. **Load supporting docs (Level 3, optional)** — `load_skill_file(…)` "
            "for reference.md or examples.md when deeper detail is needed.\n"
            "4. **Run scripts (Level 3, optional)** — `execute_skill_script(…)` "
            "when the skill's instructions ask you to run a bundled utility.\n"
            "5. **Apply selectively** — only use skills genuinely relevant to the task.\n\n"
        )
        catalog += "**Token efficiency**: skill content is loaded only when needed.\n"

        return catalog
    
    def _format_skills_section(self, skills: List[str]) -> str:
        """
        Format multiple skills into a cohesive instruction section (for full content mode).
        
        Args:
            skills: List of skill content strings
            
        Returns:
            Formatted skills instruction block
        """
        if not skills:
            return ""
        
        # Header
        header = "# SPECIALIZED SKILLS\n"
        header += "The following skills have been loaded to enhance your capabilities:\n\n"
        
        # Combine skills with separators
        skills_content = "\n\n---\n\n".join(skills)
        
        # Footer
        footer = "\n\n---\n"
        footer += "**IMPORTANT**: Apply the instructions from these skills when relevant to the user's query.\n"
        footer += "Skills are modular enhancements - use them when needed, but don't force their application.\n"
        
        return header + skills_content + footer
    
    async def validate_skill_ids(self, skill_ids: List[str]) -> dict:
        """
        Validate that skill IDs exist in the registry.
        
        Useful for pre-flight checks before agent initialization.
        
        Args:
            skill_ids: List of skill IDs to validate
            
        Returns:
            Dictionary with validation results:
            {
                "valid": ["113", "114"],
                "invalid": ["999"],
                "total_requested": 3
            }
        """
        if not skill_ids:
            return {"valid": [], "invalid": [], "total_requested": 0}
        
        logger.debug(f"Validating {len(skill_ids)} skill IDs")
        
        valid = []
        invalid = []
        
        for skill_id in skill_ids:
            try:
                if skill_id.startswith(PORTAL_SKILL_PREFIX):
                    from app.storage.connection import SessionLocal
                    from app.storage.portal_skills_repository import get_portal_skill_by_id

                    raw_id = skill_id[len(PORTAL_SKILL_PREFIX):]
                    try:
                        numeric_id = int(raw_id)
                    except ValueError:
                        invalid.append(skill_id)
                        continue

                    with SessionLocal() as session:
                        portal_skill = get_portal_skill_by_id(session=session, skill_id=numeric_id)

                    if portal_skill:
                        valid.append(skill_id)
                    else:
                        invalid.append(skill_id)
                else:
                    await self.registry_service.get_skill(skill_id, use_cache=True)
                    valid.append(skill_id)
            except MCPRegistryNotFoundError:
                invalid.append(skill_id)
            except Exception as e:
                logger.warning(f"Error validating skill {skill_id}: {e}")
                invalid.append(skill_id)
        
        result = {
            "valid": valid,
            "invalid": invalid,
            "total_requested": len(skill_ids)
        }
        
        logger.info(
            f"Skill validation complete: {len(valid)} valid, {len(invalid)} invalid"
        )
        
        return result


# ============================================================================
# Singleton Instance (Optional)
# ============================================================================

_service_instance: Optional[SkillsInstructionService] = None


def get_skills_instruction_service() -> SkillsInstructionService:
    """
    Get the singleton instance of SkillsInstructionService.
    
    Returns:
        SkillsInstructionService instance
    """
    global _service_instance
    if _service_instance is None:
        _service_instance = SkillsInstructionService()
    return _service_instance
