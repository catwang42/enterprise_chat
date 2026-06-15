"""
Skills Tools Package — Level 3 Supporting Files

Provides the tool set that the LangGraph agent uses for the three-level
progressive disclosure architecture:

  Level 1 — Metadata injected in system prompt (skills catalog)
  Level 2 — load_skill_content(): full SKILL.md instructions loaded on-demand
  Level 3 — load_skill_file() / execute_skill_script(): supporting files & scripts

The :class:`SkillToolRegistry` is the single entry-point used by
``MCPConnectionManager.setup_local_tools()`` to obtain the complete list of
skill-related LangChain tools in a modular, extensible way.
"""

from app.tools.skills.registry import SkillToolRegistry

__all__ = ["SkillToolRegistry"]
