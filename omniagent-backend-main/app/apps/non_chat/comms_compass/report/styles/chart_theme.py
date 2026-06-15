"""
Energon Report — Chart Theme (Python mirror of tokens.css)

Single source of truth for Plotly and matplotlib chart styling.
Mirrors the CSS design tokens so charts visually align with the HTML report.

When updating tokens.css, update the corresponding values here.
"""

from __future__ import annotations

CHART_THEME: dict = {
    # Typography
    "font_family": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
    "font_size_axis_title": 15,
    "font_size_axis_tick": 12,
    "font_size_legend": 14,
    "font_size_annotation": 13,
    "font_size_hover": 13,

    # Primary palette
    "accent": "#a855f7",
    "accent_dark": "#9333ea",
    "text_color": "#333",
    "text_muted": "#666",
    "grid_color": "rgba(0, 0, 0, 0.1)",
    "bg_transparent": "rgba(0, 0, 0, 0)",

    # Quadrant colours (scatter + quadrant cards)
    "quadrant_colors": {
        "Amplify": "#3498db",
        "Boost": "#f39c12",
        "Continue": "#00b14f",
        "Deprioritise": "#e74c3c",
    },

    # Line chart colours
    "line_regional": "#95a5a6",
    "line_country": "#00b14f",

    # Change indicators
    "color_positive": "#2e7d32",
    "color_negative": "#c62828",
}


def plotly_font(*, size: float, color: str | None = None) -> dict:
    """Build a Plotly font dict using the shared theme."""
    d: dict = {"family": CHART_THEME["font_family"], "size": size}
    if color is not None:
        d["color"] = color
    return d
