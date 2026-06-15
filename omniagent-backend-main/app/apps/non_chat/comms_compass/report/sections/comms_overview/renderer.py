"""
Metrics Overview section renderer.

Renders the Open Rate and STC subsections with:
- Narrative text
- Line chart embed (via ChartFactory / embed helper)
- Month-over-month comparison tables
"""

from __future__ import annotations

import logging

from ...charts.embed import embed_plotly_chart
from ..base import ReportSection, SectionOutput
from ..context import ReportContext

logger = logging.getLogger(__name__)


class Renderer(ReportSection):
    section_id = "comms_overview"
    display_name = "Metrics Overview"

    def render(self, context: ReportContext, **params) -> SectionOutput:
        metrics = params.get("metrics", ["open_rate", "stc"])
        country = context.country or "the country"

        parts: list[str] = []

        parts.append(
            '<div class="section-title-block">'
            '<h1 class="section-title">Metrics Overview</h1>'
            '<p class="section-subtitle">'
            'How your push marketing campaigns are performing across all verticals.'
            '</p>'
            '</div>'
        )

        if "open_rate" in metrics:
            parts.append(self._render_metric_block(
                title="Open Rate",
                narrative=context.open_rate_data.get("narrative", ""),
                chart_json=context.open_rate_chart_monthly,
                mom_table_html=context.open_rate_mom_table,
                alt_chart_json=context.open_rate_chart_monthly_alt,
            ))

        if "stc" in metrics:
            parts.append(self._render_metric_block(
                title="Session Traffic Contribution",
                narrative=context.stc_data.get("narrative", ""),
                chart_json=context.stc_chart_monthly,
                mom_table_html=context.stc_mom_table,
                alt_chart_json=context.stc_chart_monthly_alt,
            ))

        return SectionOutput(html="\n".join(parts))

    @staticmethod
    def _render_metric_block(
        title: str,
        narrative: str,
        chart_json: str,
        mom_table_html: str,
        alt_chart_json: str = "",
    ) -> str:
        parts: list[str] = [f'<h2 class="subsection-header">{title}</h2>']

        if narrative:
            parts.append(f'<div class="narrative-text"><p>{narrative}</p></div>')

        active_chart = alt_chart_json or chart_json
        chart_height = 380

        chart_html = (
            embed_plotly_chart(active_chart, height=chart_height)
            if active_chart
            else ""
        )

        if chart_html and mom_table_html:
            # Side-by-side: chart left (60%), table right (40%)
            parts.append(
                '<div class="metrics-side-by-side">'
                f'<div class="metrics-chart-col">{chart_html}</div>'
                f'<div class="metrics-table-col">{mom_table_html}</div>'
                "</div>"
            )
        elif chart_html:
            parts.append(chart_html)
        elif mom_table_html:
            parts.append(f'<div style="margin-top:var(--spacing-lg);">{mom_table_html}</div>')

        return "\n".join(parts)
