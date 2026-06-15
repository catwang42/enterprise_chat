"""
Skill Venv Manager

Manages isolated Python virtual environments for skill scripts.

Design
------
Every skill that ships a requirements.txt gets its own venv, keyed by:

    /tmp/skill_envs/{skill_id}_{sha256(requirements_text)[:16]}/

Keying on the *content hash* means:
  - If a skill's requirements.txt changes, a fresh venv is created automatically.
  - If two different skills share identical requirements, they reuse the same venv.
  - Stale venvs are never used — the hash acts as a self-invalidating cache key.

Fast path
---------
Before creating any venv, we check whether every requirement in the file is
already satisfied by the server's installed packages (pyproject.toml / site-packages).
If all are satisfied, we skip venv creation entirely and run in the server
environment.  This avoids the overhead of venv creation for skills whose
dependencies are already bundled with the portal (e.g. pandas, httpx, etc.).

Concurrency
-----------
Multiple Gunicorn workers may trigger the same skill simultaneously before the
venv exists.  An exclusive ``fcntl`` file lock ensures only one worker runs
``pip install``; the rest wait and then reuse the venv that was created.

User visibility
---------------
Every stage emits a human-readable message.  The caller collects these and
includes them in the tool response so users can see exactly what is happening —
no black box.
"""

import asyncio
import fcntl
import hashlib
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Post-install hooks
# ---------------------------------------------------------------------------
#
# Some pip packages need a secondary runtime-artifact download that cannot be
# expressed in requirements.txt (e.g. Playwright needs browser binaries, NLTK
# needs corpora, spaCy needs language models).
#
# This allowlist maps a canonical pip package name (lowercase) to the command
# that must be run once inside the newly created venv.  Only packages listed
# here are eligible — skill authors cannot inject arbitrary commands.
#
# Format:  package_name_lower -> {"cmd": [...], "artifact_check": callable}
#   - cmd: command tokens; use "VENV_PYTHON" as a placeholder.
#   - artifact_check: called with (venv_path) → True if artifact already exists.
#     Hooks are skipped when the artifact is already present, making every hook
#     idempotent — safe to call on both fresh and cached venvs.
#
# PLAYWRIGHT_BROWSERS_PATH is pinned to the venv directory so browser binaries
# are co-located with the venv and automatically invalidated when requirements
# change (new hash → new venv path → empty artifact dir → hook re-runs).
#
def _playwright_artifact_exists(venv_path: Path) -> bool:
    """True when at least one Chromium variant binary exists in the browser cache."""
    browser_dir = _venv_browser_cache(venv_path)
    if not browser_dir.is_dir():
        return False
    # Playwright unpacks browsers into chromium*/chrome-headless-shell-*/chrome-headless-shell
    return any(browser_dir.rglob("chrome-headless-shell"))


_POST_INSTALL_HOOKS: dict[str, dict] = {
    "playwright": {
        "cmd": ["VENV_PYTHON", "-m", "playwright", "install", "chromium"],
        "artifact_check": _playwright_artifact_exists,
    },
}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Base directory for skill venvs.  /tmp is always writable in Linux containers
# even when the rest of the filesystem is read-only.  Override via env var for
# persistent storage across pod restarts (e.g. a mounted PVC).
_VENV_BASE = Path(os.environ.get("SKILL_VENV_BASE", "/tmp/skill_envs"))

# Maximum time (seconds) to wait for venv creation + pip install.
# Large packages like torch can take 3–4 minutes on a cold network.
try:
    _VENV_CREATE_TIMEOUT_SECONDS: int = int(
        os.environ.get("SKILL_VENV_CREATE_TIMEOUT", "300")
    )
except ValueError:
    _VENV_CREATE_TIMEOUT_SECONDS = 300

# Maximum time to wait to acquire the creation lock before giving up.
_LOCK_ACQUIRE_TIMEOUT_SECONDS: int = _VENV_CREATE_TIMEOUT_SECONDS + 30


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _requirements_hash(requirements_text: str) -> str:
    """Return a 16-char hex digest of the requirements content (cache key)."""
    return hashlib.sha256(requirements_text.encode()).hexdigest()[:16]


def _venv_path(skill_id: str, req_hash: str) -> Path:
    return _VENV_BASE / f"{skill_id}_{req_hash}"


def _venv_python(venv_path: Path) -> Path:
    return venv_path / "bin" / "python3"


def _venv_browser_cache(venv_path: Path) -> Path:
    """Return the Playwright browser cache directory for a given venv."""
    return venv_path / "playwright_browsers"


def _lock_path(venv_path: Path) -> Path:
    return venv_path.parent / f"{venv_path.name}.lock"


def _is_venv_ready(venv_path: Path) -> bool:
    """Return True only when the venv Python binary exists and is executable."""
    python = _venv_python(venv_path)
    return python.is_file() and os.access(python, os.X_OK)


def _ensure_base_dir() -> None:
    """Create the base directory and verify it is writable.  Raises OSError."""
    _VENV_BASE.mkdir(parents=True, exist_ok=True)
    probe = _VENV_BASE / ".write_probe"
    probe.touch()
    probe.unlink()


def _count_requirement_lines(requirements_text: str) -> int:
    return sum(
        1
        for l in requirements_text.splitlines()
        if l.strip() and not l.strip().startswith("#")
    )


def _requirement_names_preview(requirements_text: str, limit: int = 5) -> str:
    names = [
        l.strip()
        for l in requirements_text.splitlines()
        if l.strip() and not l.strip().startswith("#")
    ]
    preview = ", ".join(f"`{n}`" for n in names[:limit])
    if len(names) > limit:
        preview += f" … (+{len(names) - limit} more)"
    return preview


# ---------------------------------------------------------------------------
# App-environment satisfaction check (fast path)
# ---------------------------------------------------------------------------

def check_app_env_satisfaction(requirements_text: str) -> dict:
    """
    Check whether ALL requirements are already satisfied by the server's
    installed packages (checked against importlib.metadata + pyproject.toml).

    Returns a dict with keys:
        all_satisfied   bool
        satisfied       list[str]   — package names that are OK
        missing         list[dict]  — packages not installed
        conflicts       list[dict]  — packages with incompatible versions
        summary         str         — user-facing one-liner for the UI
    """
    from app.tools.skills.dependency_manager import check_requirements

    result = check_requirements(requirements_text)

    n_ok = len(result["satisfied"])
    n_miss = len(result["missing"])
    n_conf = len(result["conflicts"])

    if result["all_satisfied"]:
        if n_ok > 0:
            names = ", ".join(f"`{n}`" for n in result["satisfied"][:5])
            suffix = f" (+{n_ok - 5} more)" if n_ok > 5 else ""
            summary = f"✅ All {n_ok} requirement(s) satisfied in the server environment: {names}{suffix}"
        else:
            summary = "✅ No external dependencies required."
    else:
        parts = []
        if n_miss:
            pkg_names = ", ".join(
                f"`{p['name']}{p['spec'] or ''}`" for p in result["missing"]
            )
            parts.append(f"{n_miss} missing ({pkg_names})")
        if n_conf:
            pkg_names = ", ".join(
                f"`{p['name']}` installed: {p['installed_version']}, needs: {p['required_spec']}"
                for p in result["conflicts"]
            )
            parts.append(f"{n_conf} conflict(s) ({pkg_names})")
        summary = (
            "⚙️ Isolated environment needed — "
            + " + ".join(parts)
            + ". Server packages are unchanged."
        )

    return {**result, "summary": summary}


# ---------------------------------------------------------------------------
# Post-install hook runner
# ---------------------------------------------------------------------------

async def _run_post_install_hooks(
    venv_path: Path,
    requirements_text: str,
    messages: List[str],
) -> None:
    """
    Detect packages in *requirements_text* that have an entry in
    ``_POST_INSTALL_HOOKS`` and run each hook inside the venv.

    Hooks are executed sequentially.  A hook failure is logged as a warning
    and appended to *messages*, but does **not** raise — the venv itself is
    still usable for scripts that don't require the runtime artifact.

    The ``PLAYWRIGHT_BROWSERS_PATH`` env var is set to the venv directory so
    browser binaries are stored alongside the venv and are invalidated
    automatically when the requirements hash changes.
    """
    python_bin = str(_venv_python(venv_path))

    # Normalise requirement names: strip version specifiers and extras
    req_names: set[str] = set()
    for line in requirements_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        # Strip extras like "playwright[experimental]" and version specs
        name = stripped.split("[")[0].split("=")[0].split(">")[0].split("<")[0].split("!")[0]
        req_names.add(name.strip().lower())

    hooks_to_run = [
        (pkg, spec)
        for pkg, spec in _POST_INSTALL_HOOKS.items()
        if pkg in req_names
    ]

    if not hooks_to_run:
        return

    # Browsers go into the venv dir so they're co-located and cache-invalidated
    # with the venv when requirements change.
    browser_cache = str(venv_path / "playwright_browsers")
    hook_env = {
        **os.environ,
        "PLAYWRIGHT_BROWSERS_PATH": browser_cache,
    }

    for pkg, spec in hooks_to_run:
        cmd_template: list[str] = spec["cmd"]
        artifact_check = spec.get("artifact_check")

        # Skip the hook entirely if the artifact already exists — idempotent.
        if artifact_check is not None and artifact_check(venv_path):
            logger.debug("Post-install hook for %s skipped — artifact already present", pkg)
            continue

        resolved_cmd = [
            python_bin if token == "VENV_PYTHON" else token
            for token in cmd_template
        ]
        messages.append(
            f"🌐 Running post-install hook for `{pkg}`: `{' '.join(resolved_cmd[-3:])}`…"
        )
        logger.info("Post-install hook for %s: %s", pkg, resolved_cmd)

        try:
            proc = await asyncio.create_subprocess_exec(
                *resolved_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=hook_env,
            )
            try:
                _, stderr_b = await asyncio.wait_for(
                    proc.communicate(),
                    timeout=300,  # browser downloads can be slow on cold networks
                )
            except asyncio.TimeoutError:
                proc.kill()
                await proc.communicate()
                msg = f"⚠️ Post-install hook for `{pkg}` timed out after 300s. Some features may not work."
                messages.append(msg)
                logger.warning("Post-install hook timed out for %s", pkg)
                continue

            if proc.returncode != 0:
                err = stderr_b.decode(errors="replace").strip()
                msg = (
                    f"⚠️ Post-install hook for `{pkg}` exited with code {proc.returncode}. "
                    "Some features requiring runtime artifacts may not work.\n"
                    f"Detail: {err[:400]}"
                )
                messages.append(msg)
                logger.warning("Post-install hook failed for %s: %s", pkg, err[:400])
            else:
                messages.append(
                    f"✅ Post-install hook for `{pkg}` completed — runtime artifacts ready."
                )
                logger.info("Post-install hook succeeded for %s", pkg)

        except OSError as exc:
            msg = f"⚠️ Could not run post-install hook for `{pkg}`: {exc}"
            messages.append(msg)
            logger.warning(msg)


# ---------------------------------------------------------------------------
# Venv creation
# ---------------------------------------------------------------------------

async def _create_venv(venv_path: Path, requirements_text: str) -> List[str]:
    """
    Create a new venv at *venv_path* and pip-install *requirements_text*.

    Returns a list of user-facing status messages.
    Raises RuntimeError with a user-friendly message on failure.
    Cleans up a partial venv directory on any failure so the next call retries.
    """
    messages: List[str] = []
    pkg_count = _count_requirement_lines(requirements_text)
    pkg_preview = _requirement_names_preview(requirements_text)

    # ---- Step 1: python -m venv ----------------------------------------- #
    messages.append("⚙️ Creating isolated Python environment…")
    logger.info("Creating venv at %s", venv_path)

    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "venv", str(venv_path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=60)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.communicate()
        raise RuntimeError(
            "Timed out creating the virtual environment (>60s). "
            "This is unusual — the server may be under heavy load. Please retry."
        )

    if proc.returncode != 0:
        raise RuntimeError(
            "Failed to create virtual environment:\n"
            + stderr_b.decode(errors="replace").strip()
        )

    # ---- Step 2: pip install ---------------------------------------------- #
    messages.append(
        f"📦 Installing {pkg_count} package(s): {pkg_preview}\n"
        "   *(first-time setup — cached for all future calls to this skill)*"
    )

    pip_bin = venv_path / "bin" / "pip"
    req_fd, req_path = tempfile.mkstemp(suffix=".txt", prefix="skill_reqs_")
    try:
        os.write(req_fd, requirements_text.encode())
        os.close(req_fd)

        logger.info("pip install -r %s into %s", req_path, venv_path)
        proc = await asyncio.create_subprocess_exec(
            str(pip_bin), "install", "-r", req_path, "--quiet",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr_b = await asyncio.wait_for(
                proc.communicate(), timeout=_VENV_CREATE_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            shutil.rmtree(venv_path, ignore_errors=True)
            raise RuntimeError(
                f"pip install timed out after {_VENV_CREATE_TIMEOUT_SECONDS}s.\n"
                "The packages may be very large or the server has restricted network "
                "access.\n\n"
                "**What to do**: ask your server admin to add the required packages "
                "to `pyproject.toml` so they are pre-installed with the portal."
            )

        if proc.returncode != 0:
            err = stderr_b.decode(errors="replace").strip()
            shutil.rmtree(venv_path, ignore_errors=True)
            raise RuntimeError(
                f"pip install failed (exit code {proc.returncode}):\n\n"
                f"```\n{err}\n```\n\n"
                "This is usually caused by a dependency conflict **within** the "
                "skill's `requirements.txt`, or a package name that doesn't exist "
                "on PyPI.  The skill author needs to fix `requirements.txt`."
            )
    finally:
        try:
            os.unlink(req_path)
        except OSError:
            pass

    messages.append(
        f"✅ Environment ready — {pkg_count} package(s) installed and cached."
    )
    logger.info("Venv created successfully at %s", venv_path)

    # ---- Step 3: post-install hooks (browser binaries, model downloads, etc.) ---- #
    await _run_post_install_hooks(venv_path, requirements_text, messages)

    return messages


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_venv_extra_env(venv_path: Path, requirements_text: str) -> dict:
    """
    Return extra environment variables that must be injected into the skill
    script subprocess so runtime artifacts installed by post-install hooks
    are discoverable.

    Currently handles:
    - ``PLAYWRIGHT_BROWSERS_PATH`` — points Playwright to the venv-local
      browser binaries installed by the post-install hook.

    Args:
        venv_path: Path to the skill's virtual environment directory.
        requirements_text: The skill's requirements.txt content (used to
            detect which hooks were run so only relevant vars are set).

    Returns:
        Dict of additional env vars to merge into the subprocess environment.
    """
    extra: dict = {}

    req_names: set[str] = set()
    for line in requirements_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name = stripped.split("[")[0].split("=")[0].split(">")[0].split("<")[0].split("!")[0]
        req_names.add(name.strip().lower())

    if "playwright" in req_names:
        extra["PLAYWRIGHT_BROWSERS_PATH"] = str(_venv_browser_cache(venv_path))

    return extra


async def get_or_create_skill_venv(
    skill_id: str,
    requirements_text: str,
) -> Tuple[Path, List[str]]:
    """
    Return the Python executable for a skill-specific virtual environment,
    creating it on first use.

    The venv is keyed by ``{skill_id}_{sha256(requirements_text)[:16]}``.
    Changing requirements.txt produces a new hash → new venv automatically.

    A ``fcntl`` exclusive lock prevents multiple Gunicorn workers from running
    ``pip install`` concurrently for the same venv.  Any worker that arrives
    while the venv is being created waits for the lock then reuses the result.

    Args:
        skill_id: Skill identifier (used in the venv directory name).
        requirements_text: Full content of the skill's requirements.txt.

    Returns:
        Tuple of (python_executable_path, user_facing_messages).

    Raises:
        OSError: If the venv base directory is not writable.
        RuntimeError: If venv creation fails (pip error, timeout, disk full).
    """
    try:
        _ensure_base_dir()
    except OSError as exc:
        raise OSError(
            f"Skill environment directory `{_VENV_BASE}` is not writable: {exc}\n"
            "Set the `SKILL_VENV_BASE` environment variable to a writable path, "
            "or ask your server admin to make `/tmp` writable."
        ) from exc

    req_hash = _requirements_hash(requirements_text)
    venv_path = _venv_path(skill_id, req_hash)
    python_bin = _venv_python(venv_path)
    messages: List[str] = []

    # ------------------------------------------------------------------ #
    # Fast path: venv already fully set up
    # ------------------------------------------------------------------ #
    if _is_venv_ready(venv_path):
        messages.append("✅ Skill environment already set up (cached).")
        logger.debug("Venv cache hit: %s", venv_path)
        # Still run post-install hooks — they are idempotent and skip
        # themselves when their artifact already exists.  This backfills
        # artifacts for venvs that were created before hooks were added,
        # and handles any hook that failed silently on first install.
        await _run_post_install_hooks(venv_path, requirements_text, messages)
        return python_bin, messages

    # ------------------------------------------------------------------ #
    # Slow path: create under an exclusive lock
    # ------------------------------------------------------------------ #
    messages.append(
        "⚙️ **First-time setup**: creating an isolated Python environment for this skill.\n"
        "   This happens once and is cached for all future calls."
    )

    lock_file = _lock_path(venv_path)
    lock_fd: Optional[int] = None
    try:
        lock_fd = os.open(str(lock_file), os.O_CREAT | os.O_WRONLY)

        # Non-blocking attempt first
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            # Another worker is already creating this venv — wait for it
            messages.append(
                "⏳ Another request is already setting up this environment. "
                "Waiting for it to finish…"
            )
            logger.info("Waiting for venv creation lock: %s", lock_file)
            loop = asyncio.get_running_loop()
            try:
                await asyncio.wait_for(
                    loop.run_in_executor(
                        None, lambda: fcntl.flock(lock_fd, fcntl.LOCK_EX)
                    ),
                    timeout=float(_LOCK_ACQUIRE_TIMEOUT_SECONDS),
                )
            except asyncio.TimeoutError:
                raise RuntimeError(
                    f"Timed out waiting for skill environment setup after "
                    f"{_LOCK_ACQUIRE_TIMEOUT_SECONDS}s.  Another request may have "
                    "failed during installation.  Please retry in a moment."
                )

        # Re-check after acquiring the lock — another worker may have created it
        if _is_venv_ready(venv_path):
            messages.append(
                "✅ Environment was set up by a concurrent request. Ready."
            )
            logger.info("Venv ready (created concurrently): %s", venv_path)
            return python_bin, messages

        # We hold the lock and the venv still doesn't exist — create it now
        creation_messages = await _create_venv(venv_path, requirements_text)
        messages.extend(creation_messages)

    finally:
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
                os.close(lock_fd)
            except OSError:
                pass
            try:
                os.unlink(str(lock_file))
            except OSError:
                pass

    return python_bin, messages
