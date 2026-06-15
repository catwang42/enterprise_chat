"""
Execute Skill Script Tool — Level 3 Script Execution

Allows the agent to run Python or shell scripts that are bundled with a skill.

Dependency handling
-------------------
1. **pyproject.toml / app env check (fast path)**
   Before creating any venv, all requirements are checked against the server's
   installed packages.  If every requirement is already satisfied, the script
   runs directly in the server environment — zero overhead, no venv needed.

2. **Isolated venv (slow path — first call only)**
   If any package is missing or at an incompatible version for the skill, a
   dedicated virtual environment is created in ``/tmp/skill_envs/`` and
   pip-installed.  The venv is keyed by ``{skill_id}_{sha256(requirements)[:16]}``
   so it is reused on every subsequent call and automatically recreated if the
   skill's requirements.txt changes.

   The server's Python environment is **never mutated**.  Each skill runs in
   complete isolation — two skills requiring different versions of the same
   library have separate venvs and never interfere.

3. **Bash scripts with requirements**
   The venv is created using the same logic.  The env var ``VENV_PYTHON`` is
   injected so bash scripts can call ``$VENV_PYTHON helper.py`` to reach the
   isolated Python interpreter.

User visibility
---------------
Every stage (dependency check, venv creation, pip install, execution) emits a
human-readable message that is prepended to the tool response.  Nothing is
hidden — users can always see what is happening.

Execution
---------
Scripts are fetched from the registry, written to a secure temp directory,
and run in a subprocess with a 60-second timeout.  Stdout + stderr are
captured and returned to the agent (truncated at 32 KB).
"""

import ast
import asyncio
import logging
import os
import shlex
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import List, Optional

from app.services.mcp_registry_service import (
    MCPRegistryError,
    MCPRegistryNotFoundError,
    get_mcp_registry_service,
)
from app.tools.skills.venv_manager import (
    check_app_env_satisfaction,
    get_or_create_skill_venv,
    get_venv_extra_env,
)

logger = logging.getLogger(__name__)

try:
    _SCRIPT_TIMEOUT_SECONDS: int = int(os.environ.get("SKILL_SCRIPT_TIMEOUT", "60"))
except ValueError:
    _SCRIPT_TIMEOUT_SECONDS = 60

_ALLOWED_EXTENSIONS = {".py", ".sh", ".bash"}
_MAX_OUTPUT_CHARS = 32_768

# argparse exits with code 2 for missing/invalid arguments
_ARGPARSE_EXIT_CODE = 2
_ARGPARSE_ERROR_PHRASES = (
    "error: the following arguments are required",
    "unrecognized arguments",
    "invalid choice",
    "expected one argument",
    "argument",
)

# Playwright: browser binary not downloaded yet
_PLAYWRIGHT_MISSING_PHRASES = (
    "executable doesn't exist at",
    "ms-playwright",
    "playwright install",
    "browsertype.launch",
    "chromium_headless_shell",
)

# Playwright: binary present but OS-level shared libraries missing (Linux servers)
_PLAYWRIGHT_SYSLIB_PHRASES = (
    "error while loading shared libraries",
    "cannot open shared object file",
    "targetclosederror",
    "libnspr4",
    "libnss3",
)


# ---------------------------------------------------------------------------
# Args coercion
# ---------------------------------------------------------------------------

def _coerce_args(args: Optional[str]) -> Optional[str]:
    """
    Normalise the ``args`` parameter to a flat space-separated string.

    LLMs may pass args in several formats:
    - Correct string:  ``"--operation add --a 3.14 --b 7"``        → pass through
    - List (raw):      ``["--operation", "add", "--a", "3.14"]``   → join with spaces
    - Dict (raw):      ``{"operation": "add", "a": 3.14, "b": 7}`` → ``--key value`` pairs
    - Pydantic-coerced list repr: ``"['--operation', 'add', ...]"``
    - Pydantic-coerced dict repr: ``"{'operation': 'add', ...}"``

    All forms are reduced to the flat string the subprocess expects.
    """
    if not args:
        return None

    # Raw list: ["--operation", "add", "--a", "3.14", "--b", "7"]
    if isinstance(args, list):
        return " ".join(str(a) for a in args) or None

    # Raw dict: {"operation": "add", "a": 3.14, "b": 7}
    if isinstance(args, dict):
        return _dict_to_args(args)

    if not isinstance(args, str):
        return str(args) or None

    stripped = args.strip()

    # Pydantic-coerced list repr: "['--operation', 'add', '--a', '3.14']"
    if stripped.startswith("[") and stripped.endswith("]"):
        try:
            parsed = ast.literal_eval(stripped)
            if isinstance(parsed, list):
                return " ".join(str(a) for a in parsed) or None
        except (ValueError, SyntaxError):
            pass

    # Pydantic-coerced dict repr: "{'operation': 'add', 'a': 3.14, 'b': 7}"
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            parsed = ast.literal_eval(stripped)
            if isinstance(parsed, dict):
                return _dict_to_args(parsed)
        except (ValueError, SyntaxError):
            pass

    return args or None


def _dict_to_args(d: dict) -> Optional[str]:
    """Convert a dict to a ``--key value`` argument string.

    Boolean values are treated as argparse flags:
    - ``True``  → ``--key`` (``action="store_true"`` style, no value follows)
    - ``False`` → flag omitted entirely (``action="store_false"`` equivalent)
    """
    parts: List[str] = []
    for k, v in d.items():
        key = k if str(k).startswith("-") else f"--{k}"
        if isinstance(v, bool):
            if v:
                parts.append(key)
            # False → omit the flag entirely
        else:
            parts.extend([key, str(v)])
    return " ".join(parts) or None


# ---------------------------------------------------------------------------
# Response formatter
# ---------------------------------------------------------------------------

def _build_response(
    script_name: str,
    skill_id: str,
    setup_log: List[str],
    status: str,
    output: str,
) -> str:
    """
    Assemble the final tool response string.

    The setup log gives users full transparency into dependency resolution and
    environment creation.  The status line clearly shows success or failure.
    The output section contains the script's stdout/stderr.
    """
    lines: List[str] = [
        f"# Script execution: `{script_name}` (skill `{skill_id}`)",
        "",
    ]

    if setup_log:
        lines.append("## Setup")
        for msg in setup_log:
            lines.append(f"- {msg}")
        lines.append("")

    lines.append(f"## Status\n{status}")
    lines.append("")
    lines.append("## Output")
    lines.append(output)

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Public tool function
# ---------------------------------------------------------------------------

async def execute_skill_script(
    skill_id: str,
    script_name: str,
    script_args: Optional[str] = None,
) -> str:
    """
    Execute a Python or shell script bundled with a skill and return its output.

    Use this tool when a skill's instructions ask you to run a bundled script
    (e.g. ``"Run scripts/process.py to generate the report"``).

    **Supported script types**:
    - ``.py``  — executed with the appropriate Python interpreter.
    - ``.sh`` / ``.bash`` — executed with ``/bin/bash``.

    **Dependency handling** (fully automatic, transparent to the user):

    - Requirements are first checked against the server's installed packages.
      If all are satisfied, the script runs immediately in the server environment.
    - If any package is missing or at a conflicting version, an isolated venv
      is created (once, then cached).  The server environment is never changed.
    - Two skills requiring different versions of the same library get separate
      venvs and never interfere with each other.

    Args:
        skill_id: The unique identifier of the skill (e.g. ``"77"``).
        script_name: Relative path to the script, e.g. ``"scripts/summarise.py"``.
        script_args: Optional command-line arguments for the script as a flat
              space-separated string (e.g. ``"--operation add --a 3.14 --b 7"``),
              a list (e.g. ``["--operation", "add", "--a", "3.14"]``),
              or a dict (e.g. ``{"operation": "add", "a": 3.14, "b": 7}``).
              All forms are normalised automatically.

    Returns:
        A formatted report containing the setup log, execution status, and the
        script's stdout/stderr output (truncated at 32 KB).

    Examples:
        >>> output = await execute_skill_script("77", "scripts/summarise.py", "--metric gmv --country SG --limit 5")
        >>> output = await execute_skill_script("187", "scripts/math_functions.py", "--operation add --a 3.14 --b 7")
    """
    if not skill_id or not script_name:
        return "Error: Both `skill_id` and `script_name` are required."

    # Normalise script_args to a flat space-separated string.
    # LLMs may pass it as a list, dict, or Pydantic-coerced repr of either.
    args = _coerce_args(script_args)

    suffix = PurePosixPath(script_name).suffix.lower()
    if suffix not in _ALLOWED_EXTENSIONS:
        return (
            f"Error: Script type `{suffix}` is not supported.  "
            f"Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}.  "
            "For `.sql` files use `load_skill_file` to read the query template."
        )

    if script_name.startswith("/") or ".." in script_name:
        return "Error: `script_name` must be a relative path without `..` components."

    logger.info(
        "Executing skill script '%s' for skill %s%s",
        script_name,
        skill_id,
        f" with args: {args}" if args else "",
    )

    setup_log: List[str] = []

    try:
        registry_service = get_mcp_registry_service()

        # Fetch skill once — reused for supporting_files fallback and requirements below.
        skill = await registry_service.get_skill(skill_id, use_cache=True)

        # ------------------------------------------------------------------ #
        # 1. Fetch script content from registry
        # ------------------------------------------------------------------ #
        script_content = await registry_service.get_skill_file(
            skill_id, script_name, use_cache=True
        )

        if script_content is None:
            # Fallback: embedded supporting_files from the cached skill object
            for sf in skill.supporting_files:
                if sf.filename == script_name and sf.content:
                    script_content = sf.content
                    break

        if not script_content:
            return (
                f"Error: Script `{script_name}` is not available for skill `{skill_id}`.  "
                "The registry may not yet expose this file, or the path may be incorrect."
            )

        # ------------------------------------------------------------------ #
        # 2. Resolve which Python / bash executable to use
        # ------------------------------------------------------------------ #

        # Prefer the requirements field populated during parsing; fall back to
        # fetching the raw file so older registry responses are still handled.
        requirements_text: Optional[str] = skill.requirements
        if not requirements_text:
            requirements_text = await registry_service.get_skill_file(
                skill_id, "requirements.txt", use_cache=True
            )

        # The Python executable used to run the script (or for VENV_PYTHON env var)
        python_exe: str = sys.executable
        # Extra env vars contributed by post-install hooks (e.g. PLAYWRIGHT_BROWSERS_PATH)
        venv_extra_env: dict = {}

        if requirements_text:
            # -- Fast path: check if app environment already satisfies all deps -- #
            env_check = check_app_env_satisfaction(requirements_text)
            setup_log.append(f"**Dependency check:** {env_check['summary']}")

            if not env_check["all_satisfied"]:
                # -- Slow path: need an isolated venv for this skill -------------- #
                try:
                    venv_python, venv_messages = await get_or_create_skill_venv(
                        skill_id, requirements_text
                    )
                    setup_log.extend(venv_messages)
                    python_exe = str(venv_python)
                    venv_extra_env = get_venv_extra_env(venv_python.parent.parent, requirements_text)
                    logger.info("Using skill venv python: %s", python_exe)

                except (RuntimeError, OSError) as exc:
                    logger.error(
                        "Venv setup failed for skill %s: %s", skill_id, exc
                    )
                    return _build_response(
                        script_name,
                        skill_id,
                        setup_log,
                        status="❌ Environment setup failed",
                        output=str(exc),
                    )
        else:
            setup_log.append(
                "✅ No `requirements.txt` — running in the server environment."
            )

        # ------------------------------------------------------------------ #
        # 3. Write script + companion files to a secure temp directory and execute
        # ------------------------------------------------------------------ #

        # Collect companion files (other .py files, data files, etc.) so that
        # relative imports and relative file access work from the script's directory.
        # requirements.txt is excluded — it was already used for dependency resolution.
        script_dir = PurePosixPath(script_name).parent  # e.g. "scripts" or "."
        companion_files = [
            sf
            for sf in skill.supporting_files
            if sf.content
            and sf.filename != script_name
            and PurePosixPath(sf.filename).name != "requirements.txt"
        ]

        if companion_files:
            setup_log.append(
                f"📁 {len(companion_files)} companion file(s) staged in the execution sandbox."
            )

        _py_ver = (
            f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        )
        _run_parts = [f"🚀 Running `{PurePosixPath(script_name).name}` · Python {_py_ver}"]
        if args:
            _run_parts.append(f"args `{args}`")
        _run_parts.append(f"timeout {_SCRIPT_TIMEOUT_SECONDS}s")
        setup_log.append(" · ".join(_run_parts))

        with tempfile.TemporaryDirectory(prefix="skill_script_") as tmpdir:
            script_path = Path(tmpdir) / PurePosixPath(script_name).name
            script_path.write_text(script_content, encoding="utf-8")
            script_path.chmod(0o700)

            # Write companion files preserving their path relative to the script's
            # directory so that `import helpers` and `open("data/config.json")` work.
            for sf in companion_files:
                sf_posix = PurePosixPath(sf.filename)
                try:
                    rel = sf_posix.relative_to(script_dir)
                except ValueError:
                    # File is outside the script's directory — place at skill root
                    rel = sf_posix
                dest = Path(tmpdir) / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(sf.content, encoding="utf-8")
                logger.debug("Staged companion file: %s → %s", sf.filename, dest)

            if suffix == ".py":
                cmd = [python_exe, str(script_path)]
            else:
                # Bash: cannot live inside a Python venv, but we expose
                # VENV_PYTHON so the script can call `$VENV_PYTHON helper.py`
                cmd = ["/bin/bash", str(script_path)]

            if args:
                try:
                    cmd.extend(shlex.split(args))
                except ValueError as exc:
                    return _build_response(
                        script_name,
                        skill_id,
                        setup_log,
                        status="❌ Argument parsing failed",
                        output=(
                            f"Could not parse `script_args` as a shell command line: {exc}\n\n"
                            "Values that contain apostrophes or unmatched quotes must be "
                            'wrapped in double quotes, e.g. `--name "John\'s Report"`. '
                            "Alternatively pass arguments as a dict: "
                            '`script_args={"name": "John\'s Report"}`.'
                        ),
                    )

            env = {
                **os.environ,
                # Hook-contributed vars (e.g. PLAYWRIGHT_BROWSERS_PATH) first so
                # explicit keys below can override them if needed.
                **venv_extra_env,
                "SKILL_ID": skill_id,
                "TMPDIR": tmpdir,
                # Let bash scripts reach the isolated interpreter
                "VENV_PYTHON": python_exe,
            }

            logger.info(
                "Running: %s … (timeout=%ds)", " ".join(cmd[:2]), _SCRIPT_TIMEOUT_SECONDS
            )

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                # DEVNULL prevents scripts that call input() or read sys.stdin
                # from blocking indefinitely waiting for user input.
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=tmpdir,
                env=env,
            )

            try:
                stdout_bytes, stderr_bytes = await asyncio.wait_for(
                    proc.communicate(),
                    timeout=_SCRIPT_TIMEOUT_SECONDS,
                )
            except asyncio.TimeoutError:
                proc.kill()
                await proc.communicate()
                return _build_response(
                    script_name,
                    skill_id,
                    setup_log,
                    status=f"❌ Timed out after {_SCRIPT_TIMEOUT_SECONDS}s",
                    output=(
                        f"Script `{script_name}` exceeded the {_SCRIPT_TIMEOUT_SECONDS}-second "
                        "execution limit.\n\n"
                        "Common causes:\n"
                        "- The script calls `input()` or reads from stdin — scripts must not "
                        "require interactive input (stdin is closed automatically).\n"
                        "- A long-running computation or network call.\n\n"
                        "Ask the skill author to break it into smaller operations or increase "
                        "the timeout via the `SKILL_SCRIPT_TIMEOUT` environment variable."
                    ),
                )

        # ------------------------------------------------------------------ #
        # 4. Format and truncate output
        # ------------------------------------------------------------------ #
        stdout = stdout_bytes.decode(errors="replace").strip()
        stderr = stderr_bytes.decode(errors="replace").strip()
        returncode = proc.returncode

        output_parts: List[str] = []
        if stdout:
            output_parts.append(f"**stdout**\n```\n{stdout}\n```")
        if stderr:
            output_parts.append(f"**stderr**\n```\n{stderr}\n```")

        # Smart truncation: prefer cutting at a line boundary so JSON/tables are
        # not split mid-line (which confuses the agent when parsing results).
        combined = "\n\n".join(output_parts) if output_parts else ""
        if len(combined) > _MAX_OUTPUT_CHARS:
            truncated = combined[:_MAX_OUTPUT_CHARS]
            last_newline = truncated.rfind("\n")
            if last_newline > _MAX_OUTPUT_CHARS // 2:
                truncated = truncated[:last_newline]
            combined = (
                truncated
                + "\n\n…*(output truncated — script should print concise summaries "
                "rather than large raw datasets)*"
            )

        # ------------------------------------------------------------------ #
        # 5. Classify the outcome and append targeted guidance
        # ------------------------------------------------------------------ #
        stderr_lower = stderr.lower() if stderr else ""

        is_argparse_error = (
            returncode == _ARGPARSE_EXIT_CODE
            and stderr
            and any(phrase in stderr_lower for phrase in _ARGPARSE_ERROR_PHRASES)
        )
        is_import_error = returncode != 0 and stderr and any(
            phrase in stderr_lower
            for phrase in ("no module named", "importerror", "cannot import name")
        )
        is_syntax_error = returncode != 0 and stderr and "syntaxerror" in stderr_lower
        is_playwright_syslib = returncode != 0 and stderr and any(
            phrase in stderr_lower for phrase in _PLAYWRIGHT_SYSLIB_PHRASES
        )
        is_playwright_missing = (
            not is_playwright_syslib
            and returncode != 0
            and stderr
            and any(phrase in stderr_lower for phrase in _PLAYWRIGHT_MISSING_PHRASES)
        )
        no_output = returncode == 0 and not stdout and not stderr

        if returncode == 0:
            status = "✅ Completed successfully"
            if no_output:
                # Script ran cleanly but printed nothing — likely writing to a file
                combined = (
                    "*(no output produced)*\n\n"
                    "⚠️ The script exited successfully but printed nothing to stdout or stderr.\n"
                    "If it writes results to a file, those files are created in an isolated "
                    "temporary sandbox and are discarded after execution completes.\n"
                    "Ask the skill author to print results to stdout "
                    "(e.g. `print(result)` or `df.to_string(sys.stdout)`)."
                )
        elif is_argparse_error:
            status = "❌ Argument error — the script received missing or invalid arguments"
            combined += (
                "\n\n---\n"
                "⚠️ **Retry with the correct `script_args` format.** "
                "Re-read the usage line in the stderr above and call `execute_skill_script` again.\n\n"
                "**Accepted `script_args` formats** (pick any — all are handled automatically):\n"
                '- Flat string:  `script_args="--operation add --a 3.14 --b 7"`\n'
                '- Dict:         `script_args={"operation": "add", "a": 3.14, "b": 7}`\n'
                '- List:         `script_args=["--operation", "add", "--a", "3.14", "--b", "7"]`'
            )
        elif is_syntax_error:
            _portal_py = (
                f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
            )
            status = "❌ Syntax error — the script failed to parse"
            combined += (
                f"\n\n---\n"
                f"⚠️ The script contains a syntax error. "
                f"This portal runs **Python {_portal_py}**. "
                f"If the skill was written for a newer Python version, some syntax may not be "
                f"supported here. Contact the skill author to fix the syntax or pin the "
                f"correct Python version in the skill's requirements."
            )
        elif is_import_error:
            status = "❌ Import error — a required module could not be loaded"
            combined += (
                "\n\n---\n"
                "⚠️ A Python package failed to import. Possible causes:\n"
                "- The package requires **system-level libraries** (e.g. `libgdal`, `ffmpeg`, "
                "`libpq`) that are not installed on this server.\n"
                "- The package name in `requirements.txt` differs from its import name.\n"
                "- The package is not available for this platform or Python version.\n\n"
                "Contact the skill author to verify the dependency requirements."
            )
        elif is_playwright_syslib:
            status = "❌ Playwright browser crashed — missing system libraries on this server"
            combined += (
                "\n\n---\n"
                "⚠️ **Chromium launched but crashed immediately due to missing OS-level shared libraries** "
                "(e.g. `libnspr4.so`, `libnss3.so`). These are Linux system packages that Chromium "
                "requires and that cannot be installed via pip.\n\n"
                "**Immediate workaround:** use `--output-format html` instead of `png`:\n"
                "```\n"
                'script_args="... --output-format html --output chart.html"\n'
                "```\n\n"
                "**Permanent fix:** these system libraries must be present on the host. "
                "Ask the portal admin to redeploy with the updated `Dockerfile` which includes "
                "`libnspr4`, `libnss3`, and the other Chromium runtime dependencies in the build stage."
            )
        elif is_playwright_missing:
            status = "❌ Playwright browser not found — runtime artifact missing"
            combined += (
                "\n\n---\n"
                "⚠️ **Playwright is installed but the Chromium browser binary is missing.**\n\n"
                "This skill uses Playwright to render charts as PNG. The browser binary "
                "is normally downloaded automatically when the skill environment is first "
                "set up. This error means that step did not complete successfully.\n\n"
                "**Immediate workaround:** use `--output-format html` instead of `png`. "
                "HTML output works without a browser and renders identically in a web viewer:\n"
                "```\n"
                'script_args="... --output-format html --output chart.html"\n'
                "```\n\n"
                "**To fix PNG output permanently:** ask the portal admin to run "
                "`playwright install chromium` in the skill execution environment, "
                "or re-trigger the skill environment setup by updating `requirements.txt`."
            )
        else:
            # Generic non-zero exit — softer language since scripts legitimately
            # use non-zero codes for "no results" or other non-error outcomes.
            status = (
                f"⚠️ Exited with code {returncode} — "
                "review the output above to determine if this is an error or expected behaviour"
            )

        logger.info(
            "%s Script '%s' finished with exit code %d",
            "✅" if returncode == 0 else "❌",
            script_name,
            returncode,
        )

        return _build_response(script_name, skill_id, setup_log, status=status, output=combined)

    except MCPRegistryNotFoundError:
        msg = f"Error: Skill `{skill_id}` does not exist in the registry."
        logger.error(msg)
        return msg

    except MCPRegistryError as exc:
        msg = f"Error: Registry error for skill `{skill_id}`: {exc}"
        logger.error(msg)
        return msg

    except Exception as exc:
        msg = (
            f"Error: Unexpected error executing `{script_name}` "
            f"for skill `{skill_id}`: {exc}"
        )
        logger.error(msg, exc_info=True)
        return msg
