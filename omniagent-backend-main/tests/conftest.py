"""Ensure repo root is on sys.path (package-mode=false; `app` is not installed as a package)."""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_root_s = str(_ROOT)
if _root_s not in sys.path:
    sys.path.insert(0, _root_s)
