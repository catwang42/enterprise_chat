"""
Skill Tool Registry — Modular Tool Assembly

Centralises the creation of all skill-related LangChain tools so that
``MCPConnectionManager.setup_local_tools()`` has a single, stable import point.

Adding new skill capabilities:
  1. Write the async function in a new module under ``app/tools/skills/``.
  2. Create a ``StructuredTool`` for it inside a factory decorated with
     ``@SkillToolRegistry.register``.
  3. That's it — no changes to ``adk_agent.py`` are needed.

Architecture (Level 2 + Level 3):

  load_skill_content    — SKILL.md full instructions (Level 2)
  load_skill_file       — reference.md / examples.md (Level 3)
  execute_skill_script  — bundled Python/shell scripts (Level 3)
"""

import logging
from typing import Any, Callable, List, Optional

logger = logging.getLogger(__name__)


class SkillToolRegistry:
    """
    Registry of factory callables that produce LangChain tool lists.

    Each factory receives ``selected_skills: List[str]`` and returns a
    (possibly empty) list of LangChain tools.  Factories are registered via
    the ``@SkillToolRegistry.register`` class decorator.
    """

    _factories: List[Callable[[List[str]], List[Any]]] = []

    @classmethod
    def register(cls, factory: Callable[[List[str]], List[Any]]) -> Callable:
        """Decorator: add a tool factory to the registry."""
        cls._factories.append(factory)
        return factory

    @classmethod
    def get_skill_tools(cls, selected_skills: Optional[List[str]]) -> List[Any]:
        """
        Build and return all skill tools for the active skill selection.

        Each registered factory is called with *selected_skills*.  Failures
        in individual factories are caught and logged so the agent degrades
        gracefully rather than crashing on startup.

        Args:
            selected_skills: List of skill IDs the user has selected, or None.

        Returns:
            Flat list of LangChain tool objects ready for ``create_react_agent``.
        """
        if not selected_skills:
            logger.debug("No skills selected — skill tools not added")
            return []

        tools: List[Any] = []

        for factory in cls._factories:
            try:
                new_tools = factory(selected_skills)
                tools.extend(new_tools)
            except Exception as exc:
                logger.warning(
                    f"Skill tool factory '{factory.__name__}' failed: {exc} "
                    "(continuing without these tools)"
                )

        tool_names = [getattr(t, "name", repr(t)) for t in tools]
        logger.info(
            f"✨ SkillToolRegistry assembled {len(tools)} skill tool(s) "
            f"for {len(selected_skills)} skill(s): {tool_names}"
        )
        return tools


# ---------------------------------------------------------------------------
# Tool factories — each decorated with @SkillToolRegistry.register
# ---------------------------------------------------------------------------


@SkillToolRegistry.register
def _load_skill_content_factory(selected_skills: List[str]) -> List[Any]:
    """Level 2: load full SKILL.md instructions on demand."""
    from langchain_core.tools import StructuredTool
    from app.tools.load_skill import load_skill_content

    tool = StructuredTool.from_function(
        coroutine=load_skill_content,
        name="load_skill_content",
        description=(
            "Load full instruction content for a specific skill (Level 2 progressive disclosure). "
            "Use when the user's query matches a skill in the catalog."
        ),
    )
    return [tool]


@SkillToolRegistry.register
def _load_skill_file_factory(selected_skills: List[str]) -> List[Any]:
    """Level 3: load supporting reference / example files."""
    from langchain_core.tools import StructuredTool
    from app.tools.skills.load_skill_file import load_skill_file

    tool = StructuredTool.from_function(
        coroutine=load_skill_file,
        name="load_skill_file",
        description=(
            "Load a supporting file (reference.md, examples.md, requirements.txt, etc.) "
            "bundled with a skill. Use AFTER loading the skill via load_skill_content when "
            "the skill's instructions reference additional documentation files. "
            "Do NOT use for .py/.sh scripts — use execute_skill_script instead."
        ),
    )
    return [tool]


@SkillToolRegistry.register
def _execute_skill_script_factory(selected_skills: List[str]) -> List[Any]:
    """Level 3: execute a Python or shell script bundled with a skill."""
    from langchain_core.tools import StructuredTool
    from app.tools.skills.execute_skill_script import execute_skill_script

    tool = StructuredTool.from_function(
        coroutine=execute_skill_script,
        name="execute_skill_script",
        description=(
            "Execute a Python (.py) or shell (.sh) script bundled with a skill. "
            "Use when a skill's instructions ask you to run a script. "
            "Returns the script's stdout/stderr output. "
            "Dependencies are resolved automatically. "
            "Pass script arguments via `script_args` as a flat space-separated string, "
            'e.g. script_args="--operation add --a 3.14 --b 7". '
            'A dict such as script_args={"operation": "add", "a": 3.14, "b": 7} is also '
            "accepted and auto-converted to --key value pairs. "
            "Always load the skill's SKILL.md first to know which script_args each script expects."
        ),
    )
    return [tool]
