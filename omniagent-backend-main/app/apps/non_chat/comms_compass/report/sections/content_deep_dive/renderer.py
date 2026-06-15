"""
Content Deep-Dive section renderer.

Produces the scatter plot, outlier note, tabbed quadrant interface with
DataTables, insights, and winning combinations.

During migration this delegates to the existing ``ReportWriterAgent``
methods for the complex quadrant/insight/winning-formula HTML generation.
Once those methods are migrated to CSS classes, the delegation is removed.
"""

from __future__ import annotations

import logging

from ...charts.embed import embed_plotly_chart
from ..base import ReportSection, SectionOutput
from ..context import ReportContext

logger = logging.getLogger(__name__)

_QUADRANT_META = {
    "amplify": {"emoji": "🔊", "label": "Amplify (A)", "css_tab": "amplify"},
    "boost": {"emoji": "⚡", "label": "Boost (B)", "css_tab": "boost"},
    "continue": {"emoji": "⭐", "label": "Continue (C)", "css_tab": "continue"},
    "deprioritise": {"emoji": "⏸️", "label": "Deprioritise (D)", "css_tab": "deprioritise"},
}


class Renderer(ReportSection):
    section_id = "content_deep_dive"
    display_name = "Content Deep-Dive"

    def render(self, context: ReportContext, **params) -> SectionOutput:
        quadrant_order = params.get(
            "quadrant_order", ["amplify", "boost", "continue", "deprioritise"]
        )
        country = context.country or "the country"
        vertical = context.vertical or "the vertical"
        product = context.product_offering or ""

        parts: list[str] = []

        parts.append(
            '<div class="section-title-block">'
            '<h1 class="section-title">Content Deep-Dive</h1>'
            '<p class="section-subtitle">'
            'Actionable patterns from your historical push content to sharpen future campaigns.'
            '</p>'
            '</div>'
        )

        parts.append('<h2 class="subsection-header">Summary</h2>')

        if context.content_data_status == "full":
            parts.append(self._render_intro(context))
            parts.append(self._render_scatter(context))
            parts.append(self._render_outlier_note(vertical))
            parts.append(self._render_quadrant_tabs(context, quadrant_order))
        elif context.content_data_status == "limited":
            parts.append(
                '<div class="report-disclaimer">'
                f"<strong>Note:</strong> Limited data available for "
                f"<strong>{product}</strong> "
                f"({context.content_count} content pieces found). "
                "Insights may not be fully representative."
                "</div>"
            )
            parts.append(self._render_scatter(context))
        else:
            parts.append(
                '<div class="report-disclaimer">'
                f"<strong>Note:</strong> Insufficient data for "
                f"<strong>{product}</strong> "
                "to generate content deep-dive insights."
                "</div>"
            )

        js = self._tab_js()
        return SectionOutput(html="\n".join(parts), js=js)

    # ── intro / scatter / outlier ────────────────────────────────────

    def _render_intro(self, ctx: ReportContext) -> str:
        lookback = ctx.content_date_range or "the available period"
        return (
            '<div class="narrative-text">'
            f"<p>We evaluated <strong>{ctx.content_count}</strong> push content "
            f"for <strong>{ctx.product_offering}</strong>. Each content is "
            "positioned on a 2×2 matrix comparing its sent volume and open rate "
            f"against benchmark thresholds for all <strong>{ctx.vertical}</strong> "
            f"content from <strong>{lookback}</strong>.</p>"
            "</div>"
        )

    @staticmethod
    def _render_scatter(ctx: ReportContext) -> str:
        if ctx.scatter_plot_chart:
            return embed_plotly_chart(ctx.scatter_plot_chart, height=725)
        return ""

    @staticmethod
    def _render_outlier_note(vertical: str) -> str:
        return (
            '<div class="report-disclaimer info" style="margin-top:var(--spacing-md);">'
            f"<strong>Note:</strong> The Open Rate Threshold is based on the "
            f"overall open rate of all <strong>{vertical}</strong> content whereas "
            f"the Sent Threshold is based on the median sent volume of all "
            f"<strong>{vertical}</strong> content. In addition, content with very "
            f"low sent volume (bottom 10% of all {vertical} content) has been "
            "excluded from this analysis to ensure meaningful insights."
            "</div>"
        )

    # ── quadrant tabs ────────────────────────────────────────────────

    def _render_quadrant_tabs(
        self, ctx: ReportContext, order: list[str],
    ) -> str:
        quadrants = ctx.quadrants or {}

        tab_buttons: list[str] = []
        tab_panels: list[str] = []

        for idx, q_key in enumerate(order):
            meta = _QUADRANT_META.get(q_key)
            if not meta:
                continue
            cap_key = q_key.capitalize()
            q_data = quadrants.get(cap_key, {})
            count = q_data.get("count", 0)
            active = " active" if idx == 0 else ""

            tab_buttons.append(
                f'<div class="quadrant-tab{active}" data-tab="{meta["css_tab"]}" '
                f'onclick="switchTab(\'{meta["css_tab"]}\')">'
                f'<span class="tab-label">{meta["emoji"]} {meta["label"]}</span>'
                f'<span class="tab-count">{count}</span>'
                f'<span class="tab-unit">messages</span>'
                f"</div>"
            )

            panel_html = self._render_quadrant_panel(q_data, cap_key, meta)
            tab_panels.append(
                f'<div id="tab-{meta["css_tab"]}" class="tab-panel{active}">'
                f"{panel_html}</div>"
            )

        return (
            '<h2 class="subsection-header">Insights Breakdown</h2>'
            f'<div class="quadrant-tabs">{"".join(tab_buttons)}</div>'
            f'{"".join(tab_panels)}'
        )

    def _render_quadrant_panel(
        self, q_data: dict, quadrant_name: str, meta: dict,
    ) -> str:
        """Delegate to existing writer methods during migration."""
        try:
            from ...report_writer_agent import ReportWriterAgent

            writer = ReportWriterAgent.__new__(ReportWriterAgent)

            table_html = writer._generate_quadrant_table(q_data, quadrant_name)
            insights_html = writer._generate_insights_section(q_data, quadrant_name)
            recommendations_html = writer._generate_recommendations_section(q_data)
            winning_html = writer._generate_winning_formulas_table(q_data)

            css_q = f"q-{meta['css_tab']}"
            return (
                f'<div class="quadrant-card {css_q}">'
                f"{table_html}"
                f"{insights_html}"
                f"{recommendations_html}"
                f"{winning_html}"
                f"</div>"
            )
        except Exception:
            logger.exception("⚡ [Marketing AI - Energon] Failed to render quadrant panel for %s", quadrant_name)
            return (
                f'<div class="quadrant-card">'
                f"<p>Unable to render {quadrant_name} panel.</p>"
                f"</div>"
            )

    # ── JS ───────────────────────────────────────────────────────────

    @staticmethod
    def _tab_js() -> str:
        return """
function switchTab(tabId) {
    document.querySelectorAll('.quadrant-tab').forEach(function(t) {
        t.classList.toggle('active', t.getAttribute('data-tab') === tabId);
    });
    document.querySelectorAll('.tab-panel').forEach(function(p) {
        var isActive = p.id === 'tab-' + tabId;
        p.classList.toggle('active', isActive);
        if (isActive) initTablesInPanel(p);
    });
}

function initTablesInPanel(panel) {
    if (typeof jQuery === 'undefined' || !jQuery.fn.DataTable) return;
    jQuery(panel).find('table.display').each(function() {
        if (!jQuery.fn.DataTable.isDataTable(this)) {
            initializeDataTable(jQuery(this));
        } else {
            jQuery(this).DataTable().columns.adjust().draw();
        }
    });
}

function initializeDataTable(tableEl) {
    try {
        var tid = tableEl.attr('id') || '';
        var isWinning = tid.indexOf('continue_table') === 0 || tid.indexOf('boost_table') === 0;
        var columnDefs = [{ targets: [3, 4], orderable: true }];
        if (isWinning) {
            columnDefs.push({ targets: '_all', className: 'dt-center' });
            tableEl.DataTable({
                pageLength: 10,
                paging: false,
                searching: false,
                order: [[4, 'desc']],
                dom: 'rt',
                columnDefs: columnDefs,
                autoWidth: false,
                responsive: false,
                retrieve: true,
                colReorder: true,
                deferRender: true
            });
        } else {
            columnDefs.push({ targets: '_all', className: 'dt-left' });
            tableEl.DataTable({
                pageLength: 10,
                order: [[4, 'desc']],
                language: {
                    search: "Search:",
                    lengthMenu: "Show _MENU_ per page",
                    paginate: { first: "First", last: "Last", next: "Next", previous: "Previous" }
                },
                lengthMenu: [[5, 10, 25, 50, -1], [5, 10, 25, 50, "All"]],
                dom: '<"top"f>rt<"bottom"lp><"clear">',
                columnDefs: columnDefs,
                autoWidth: false,
                responsive: false,
                retrieve: true,
                colReorder: true,
                deferRender: true
            });
        }
    } catch (e) {
        console.error('DataTable init error:', e);
    }
}

(function() {
    function initFirstTab() {
        var active = document.querySelector('.tab-panel.active');
        if (active) {
            initTablesInPanel(active);
        } else {
            setTimeout(initFirstTab, 300);
        }
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initFirstTab);
    } else {
        setTimeout(initFirstTab, 200);
    }
})();
"""
