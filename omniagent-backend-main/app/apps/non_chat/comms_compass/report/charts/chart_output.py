"""
Chart output for interactive web rendering.

``ChartOutput`` wraps a Plotly JSON string (for interactive web) or a
pre-rendered HTML table.
"""

from __future__ import annotations

from dataclasses import dataclass

from .embed import embed_plotly_chart


@dataclass
class ChartOutput:
    """A chart serialised for web (Plotly) or an HTML table."""

    plotly_json: str | None = None
    html_table: str | None = None

    def to_web_html(self, height: int = 325) -> str:
        """Render for an interactive web report (Plotly or raw HTML table)."""
        if self.plotly_json:
            return embed_plotly_chart(self.plotly_json, height=height)
        if self.html_table:
            return self.html_table
        return (
            '<div style="padding: 1rem; background: #f8f9fa; border-radius: 4px; '
            'text-align: center; color: #666;">Chart not available</div>'
        )
