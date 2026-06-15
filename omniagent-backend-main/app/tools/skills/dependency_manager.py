"""
Skill Dependency Manager

Validates Python package requirements declared by skill scripts against the
currently running environment.  This module never auto-installs packages
(unsafe in production); instead it produces detailed reports so the agent can
inform users of missing or conflicting dependencies.

Checks are layered:
  1. Is the package importable?  (importlib.metadata)
  2. Is the installed version compatible with the requirement?  (packaging)
  3. Is the package declared in pyproject.toml?  (toml)
"""

import importlib.metadata
import logging
import re
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

# Resolve pyproject.toml relative to the project root (four levels up from here)
_PYPROJECT_PATH = Path(__file__).resolve().parent.parent.parent.parent / "pyproject.toml"

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _installed_version(package_name: str) -> Optional[str]:
    """Return the installed version string for *package_name*, or None."""
    try:
        return importlib.metadata.version(package_name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _version_satisfies(installed: str, specifier_str: str) -> Optional[bool]:
    """
    Return True/False when the installed version satisfies *specifier_str*.
    Returns None when the ``packaging`` library is unavailable.
    """
    try:
        from packaging.specifiers import SpecifierSet
        from packaging.version import Version

        return Version(installed) in SpecifierSet(specifier_str)
    except ImportError:
        logger.debug("packaging library not available; skipping version constraint check")
        return None
    except Exception as exc:
        logger.debug(f"Version check error for specifier '{specifier_str}': {exc}")
        return None


def _pyproject_dependencies() -> dict:
    """Return the [tool.poetry.dependencies] dict from pyproject.toml, or {}."""
    try:
        import toml

        if not _PYPROJECT_PATH.exists():
            return {}
        data = toml.load(_PYPROJECT_PATH)
        return data.get("tool", {}).get("poetry", {}).get("dependencies", {})
    except Exception as exc:
        logger.debug(f"Could not read pyproject.toml: {exc}")
        return {}


def _normalize(name: str) -> str:
    """PEP-503 normalise a package name."""
    return re.sub(r"[-_.]+", "-", name).lower()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def check_package(package_name: str, required_spec: Optional[str] = None) -> dict:
    """
    Check whether *package_name* is installed and, optionally, version-compatible.

    Args:
        package_name: PyPI package name (e.g. ``"pandas"``).
        required_spec: Version specifier without the package name
                       (e.g. ``">=1.0.0"``, ``"~=2.0"``, ``"==1.5.3"``).

    Returns:
        A dict with keys:

        * ``installed`` (bool) — whether the package is importable.
        * ``installed_version`` (str | None) — the installed version string.
        * ``required_spec`` (str | None) — the specifier passed in.
        * ``compatible`` (bool | None) — True/False, or None when unknown.
        * ``in_pyproject`` (bool) — whether it is declared in pyproject.toml.
        * ``message`` (str) — human-readable status line.
    """
    installed_version = _installed_version(package_name)
    in_pyproject = is_in_pyproject(package_name)

    if installed_version is None:
        return {
            "installed": False,
            "installed_version": None,
            "required_spec": required_spec,
            "compatible": False,
            "in_pyproject": in_pyproject,
            "message": (
                f"Package '{package_name}' is not installed."
                + (" (listed in pyproject.toml but not installed)" if in_pyproject else "")
            ),
        }

    if not required_spec:
        return {
            "installed": True,
            "installed_version": installed_version,
            "required_spec": None,
            "compatible": True,
            "in_pyproject": in_pyproject,
            "message": f"Package '{package_name}' v{installed_version} is installed.",
        }

    compatible = _version_satisfies(installed_version, required_spec)

    if compatible is True:
        message = (
            f"Package '{package_name}' v{installed_version} satisfies {required_spec}."
        )
    elif compatible is False:
        message = (
            f"VERSION CONFLICT: '{package_name}' v{installed_version} is installed "
            f"but the skill requires {required_spec}."
        )
    else:
        message = (
            f"Package '{package_name}' v{installed_version} is installed "
            f"(could not verify constraint {required_spec} — packaging library unavailable)."
        )

    return {
        "installed": True,
        "installed_version": installed_version,
        "required_spec": required_spec,
        "compatible": compatible,
        "in_pyproject": in_pyproject,
        "message": message,
    }


def is_in_pyproject(package_name: str) -> bool:
    """
    Return True if *package_name* appears in ``[tool.poetry.dependencies]``.

    Normalises both the query name and the stored names so that ``my-pkg``
    matches ``my_pkg`` etc.
    """
    deps = _pyproject_dependencies()
    query = _normalize(package_name)
    return any(_normalize(dep) == query for dep in deps)


def check_requirements(requirements_text: str) -> dict:
    """
    Parse *requirements_text* (``requirements.txt`` format) and check every
    package against the running environment.

    Args:
        requirements_text: Content of a requirements.txt file.

    Returns:
        A dict with keys:

        * ``all_satisfied`` (bool) — True when nothing is missing/conflicting.
        * ``missing`` (list[dict]) — packages not installed.
        * ``conflicts`` (list[dict]) — packages with incompatible versions.
        * ``satisfied`` (list[str]) — package names that are OK.
        * ``report`` (str) — human-readable multi-line summary.
    """
    missing: List[dict] = []
    conflicts: List[dict] = []
    satisfied: List[str] = []

    _req_re = re.compile(r"^([A-Za-z0-9_\-\.]+)([><=!~^].*)?$")

    for raw_line in requirements_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        match = _req_re.match(line)
        if not match:
            logger.debug(f"Skipping unparseable requirement line: {line!r}")
            continue

        name = match.group(1)
        spec = (match.group(2) or "").strip() or None

        result = check_package(name, spec)

        if not result["installed"]:
            missing.append({
                "name": name,
                "spec": spec,
                "in_pyproject": result["in_pyproject"],
                "message": result["message"],
            })
        elif result["compatible"] is not True:
            # compatible is False (version mismatch) or None (packaging unavailable —
            # treat conservatively as a conflict to ensure venv isolation is used).
            conflicts.append({
                "name": name,
                "installed_version": result["installed_version"],
                "required_spec": spec,
                "in_pyproject": result["in_pyproject"],
                "message": result["message"],
            })
        else:
            satisfied.append(name)

    # Build human-readable report
    lines = []
    if satisfied:
        lines.append(f"✅ Satisfied ({len(satisfied)}): {', '.join(satisfied)}")
    if missing:
        lines.append(f"❌ Missing ({len(missing)}):")
        for pkg in missing:
            tag = "(in pyproject.toml)" if pkg["in_pyproject"] else "(NOT in pyproject.toml)"
            lines.append(f"   - {pkg['name']}{pkg['spec'] or ''} {tag}")
    if conflicts:
        lines.append(f"⚠️  Version conflicts ({len(conflicts)}):")
        for pkg in conflicts:
            lines.append(f"   - {pkg['message']}")

    report = "\n".join(lines) if lines else "No dependencies checked."

    return {
        "all_satisfied": len(missing) == 0 and len(conflicts) == 0,
        "missing": missing,
        "conflicts": conflicts,
        "satisfied": satisfied,
        "report": report,
    }
