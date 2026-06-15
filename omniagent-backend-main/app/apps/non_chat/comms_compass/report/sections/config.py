"""
Report layout configuration.

``DEFAULT_REPORT_LAYOUT`` controls which sections render, in what order, and
with what parameters.  To add a new section:

1. Create a renderer in ``sections/<section_id>/renderer.py``
2. Register it in ``SECTION_REGISTRY``
3. Add an entry to ``DEFAULT_REPORT_LAYOUT``
"""

from __future__ import annotations

from typing import Any

DEFAULT_REPORT_LAYOUT: list[dict[str, Any]] = [
    {
        "id": "ai_disclaimer",
        "enabled": False,
    },
    {
        "id": "executive_summary",
        "enabled": True,
        "params": {
            "show_leaderboard": True,
        },
    },
    {
        "id": "comms_overview",
        "enabled": True,
        "params": {
            "metrics": ["open_rate", "stc"],
        },
    },
    {
        "id": "content_deep_dive",
        "enabled": True,
        "params": {
            "quadrant_order": ["amplify", "boost", "continue", "deprioritise"],
        },
    },
]
