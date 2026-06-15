"""
Executive Summary section renderer.

Produces the At-A-Glance metrics, regional leaderboard, and
Start/Continue/Stop strategy cards.

During the migration period this delegates to the existing
``ReportWriterAgent`` methods.  Once all inline styles are
migrated to CSS classes, the delegation will be removed.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

from ..base import ReportSection, SectionOutput
from ..context import ReportContext

logger = logging.getLogger(__name__)

_COUNTRY_FLAGS: dict[str, str] = {
    "Singapore": "🇸🇬", "Malaysia": "🇲🇾", "Thailand": "🇹🇭",
    "Philippines": "🇵🇭", "Indonesia": "🇮🇩", "Vietnam": "🇻🇳",
    "Cambodia": "🇰🇭", "Myanmar": "🇲🇲",
}


class Renderer(ReportSection):
    section_id = "executive_summary"
    display_name = "Executive Summary"

    def render(self, context: ReportContext, **params) -> SectionOutput:
        show_leaderboard = params.get("show_leaderboard", True)

        analysis_month = self._resolve_analysis_month(context)
        prev_month = self._resolve_prev_month(context)
        scs_insights = self._resolve_scs(context)

        section_header = self._render_section_header(analysis_month)

        trend_info = self._build_trend_info(context)
        metrics_html = self._render_metrics_grid(trend_info)
        leaderboard_html = (
            self._render_leaderboard(context, analysis_month, prev_month)
            if show_leaderboard and context.benchmarking else ""
        )
        scs_html = self._render_scs_cards(scs_insights)
        winning_html = self._render_winning_combinations(context)

        html = (
            f'<div class="exec-summary-container">'
            f"{section_header}"
            f"{metrics_html}"
            f"{leaderboard_html}"
            f"{scs_html}"
            f"{winning_html}"
            f"</div>"
        )

        return SectionOutput(html=html, js=self._wc_tab_js())

    # ── helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _resolve_analysis_month(ctx: ReportContext) -> str:
        if ctx.analysis_end_date:
            try:
                return datetime.strptime(ctx.analysis_end_date, "%Y-%m-%d").strftime("%B %Y")
            except Exception:
                return ctx.analysis_end_date
        return "N/A"

    @staticmethod
    def _resolve_prev_month(ctx: ReportContext) -> str:
        if ctx.analysis_start_date:
            try:
                d = datetime.strptime(ctx.analysis_start_date, "%Y-%m-%d")
                # Go back one month from the start of the analysis period
                if d.month == 1:
                    prev = d.replace(year=d.year - 1, month=12)
                else:
                    prev = d.replace(month=d.month - 1)
                return prev.strftime("%b %Y")
            except Exception:
                pass
        return "prev month"

    @staticmethod
    def _resolve_scs(ctx: ReportContext) -> dict:
        es = ctx.executive_summary
        if es and (es.get("start") or es.get("continue") or es.get("stop")):
            return es
        quad = ctx.quadrants
        return {
            "start": [
                f"Scale high-engagement content from the Amplify quadrant "
                f"({quad.get('Amplify', {}).get('count', 0)} templates) by increasing send volume.",
            ],
            "continue": [
                f"Replicate winning value proposition + tone combinations from "
                f"Continue quadrant ({quad.get('Continue', {}).get('count', 0)} star performers).",
            ],
            "stop": [
                f"Discontinue underperforming content patterns from Deprioritise quadrant "
                f"({quad.get('Deprioritise', {}).get('count', 0)} templates).",
            ],
        }

    # ── trend parsing ────────────────────────────────────────────────

    @staticmethod
    def _parse_trend(mom_str: str | None) -> tuple[str, str, str]:
        """Return (css_class, display_value, vs_label)."""
        if not mom_str or mom_str == "N/A":
            return "neutral", "—", ""
        try:
            s = str(mom_str).strip()
            m = re.search(r"([+-]?\d+\.?\d*)\s*(pp|%)", s)
            if m:
                val, unit = m.group(1), m.group(2)
                sep = "" if unit == "%" else " "
                cls = "positive" if float(val) > 0 else "negative"
                arrow = "↑" if float(val) > 0 else "↓"
                return cls, f"{arrow} {val}{sep}{unit}", "vs prev month"
            return "neutral", "—", ""
        except Exception:
            return "neutral", "—", ""

    @staticmethod
    def _format_volume(val: Any) -> str:
        if val is None or val == "N/A":
            return "N/A"
        try:
            v = float(val)
            if v >= 1_000_000:
                return f"{v / 1_000_000:.2f}M"
            if v >= 1_000:
                return f"{v / 1_000:.1f}K"
            return f"{v:,.0f}"
        except (ValueError, TypeError):
            return str(val)

    def _build_trend_info(self, ctx: ReportContext) -> list[dict]:
        def _vol_trend(v: Any) -> str:
            if v is None or v == "N/A":
                return "N/A"
            if isinstance(v, (int, float)):
                return f"{'+' if v >= 0 else ''}{v:.1f}%"
            return str(v)

        vm = ctx.volume_metrics or {}
        or_cls, or_chg, or_vs = self._parse_trend(ctx.open_rate_data.get("mom_trend"))
        stc_cls, stc_chg, stc_vs = self._parse_trend(ctx.stc_data.get("mom_trend"))
        sv_cls, sv_chg, sv_vs = self._parse_trend(_vol_trend(vm.get("sent_volume_change")))
        ov_cls, ov_chg, ov_vs = self._parse_trend(_vol_trend(vm.get("opened_volume_change")))
        ts_cls, ts_chg, ts_vs = self._parse_trend(_vol_trend(vm.get("total_sessions_change")))
        uc_cls, uc_chg, uc_vs = self._parse_trend(_vol_trend(vm.get("unique_content_change")))

        return [
            {"label": "OPEN RATE", "value": ctx.open_rate_data.get("current_value", "N/A"), "cls": or_cls, "chg": or_chg, "vs": or_vs},
            {"label": "STC", "value": ctx.stc_data.get("current_value", "N/A"), "cls": stc_cls, "chg": stc_chg, "vs": stc_vs},
            {"label": "SENT VOLUME", "value": self._format_volume(vm.get("sent_volume_current")), "cls": sv_cls, "chg": sv_chg, "vs": sv_vs},
            {"label": "OPENED VOLUME", "value": self._format_volume(vm.get("opened_volume_current")), "cls": ov_cls, "chg": ov_chg, "vs": ov_vs},
            {"label": "TOTAL SESSIONS", "value": self._format_volume(vm.get("total_sessions_current")), "cls": ts_cls, "chg": ts_chg, "vs": ts_vs},
            {"label": "UNIQUE CONTENT", "value": str(ctx.content_variety.get("unique_count", "N/A")), "cls": uc_cls, "chg": uc_chg, "vs": uc_vs},
        ]

    @staticmethod
    def _render_section_header(analysis_month: str) -> str:
        return (
            '<div class="section-title-block">'
            '<h1 class="section-title">Executive Summary</h1>'
            f'<p class="section-subtitle">'
            f"A snapshot of your country\u2019s performance in push marketing campaigns "
            f"and strategic recommendations based on {analysis_month} data."
            f'</p>'
            '</div>'
        )

    def _render_metrics_grid(self, metrics: list[dict]) -> str:
        cards = []
        for m in metrics:
            cards.append(
                f'<div class="report-metric-card">'
                f'<div class="metric-label">{m["label"]}</div>'
                f'<div class="metric-value">{m["value"]}</div>'
                f'<div class="metric-trend {m["cls"]}">'
                f'<span class="trend-value">{m["chg"]}</span>'
                f'<span class="trend-label">{m["vs"]}</span>'
                f'</div></div>'
            )
        return (
            f'<h2 class="subsection-header">Key Metrics</h2>'
            f'<div class="metrics-grid">{"".join(cards)}</div>'
        )

    def _render_scs_cards(self, scs: dict) -> str:
        def _items(lst: list) -> str:
            if not lst:
                return '<li style="color:var(--color-text-muted);font-style:italic;">No items available</li>'
            return "".join(f"<li>{item}</li>" for item in lst)

        _copy_icon = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" '
            'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            '<rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>'
            '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>'
            '</svg>'
        )

        return (
            '<div class="scs-section" style="margin-top:2rem;margin-bottom:2rem;">'
            '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--spacing-sm);">'
            '<h2 class="subsection-header" style="margin-bottom:0;">Recommended Actions</h2>'
            f'<button class="scs-copy-btn" onclick="copyScsInsights(this)" title="Copy all recommendations to clipboard">'
            f'{_copy_icon}Copy All'
            '</button>'
            '</div>'
            '<p class="section-disclaimer" style="margin-bottom:var(--spacing-md);">'
            'Recommendations outlined here are summarised and synthesised by AI to guide you '
            'in improving your push marketing content. These insights are grounded in actual '
            'historical performance data of your campaigns. '
            'We encourage teams to apply their own context and judgment.'
            '</p>'
            '<div class="scs-grid">'
            '<div class="scs-card scs-start">'
            '<h3 class="scs-title"><span class="scs-indicator"></span>Start</h3>'
            '<p class="scs-descriptor">New initiatives worth testing now</p>'
            f'<ul class="scs-list">{_items(scs.get("start"))}</ul>'
            '</div>'
            '<div class="scs-card scs-continue">'
            '<h3 class="scs-title"><span class="scs-indicator"></span>Continue</h3>'
            '<p class="scs-descriptor">Proven strategies delivering consistent results</p>'
            f'<ul class="scs-list">{_items(scs.get("continue"))}</ul>'
            '</div>'
            '<div class="scs-card scs-stop">'
            '<h3 class="scs-title"><span class="scs-indicator"></span>Stop</h3>'
            '<p class="scs-descriptor">Underperforming patterns to phase out</p>'
            f'<ul class="scs-list">{_items(scs.get("stop"))}</ul>'
            '</div>'
            '</div>'  # scs-grid
            '</div>'  # scs-section
        )

    # ── winning combinations ─────────────────────────────────────────

    @staticmethod
    def _slug(label: str) -> str:
        """Convert a label to a safe HTML id fragment."""
        import re as _re
        return _re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")

    @staticmethod
    def _combo_table(rows: list[dict]) -> str:
        """Render a winning-combinations mini-table (plain HTML, no DataTables)."""
        if not rows:
            return (
                '<p style="color:var(--color-text-muted);font-style:italic;'
                'font-size:var(--font-size-sm);">No combinations available.</p>'
            )

        header = (
            '<table class="winning-combo-table">'
            "<thead><tr>"
            "<th>Value Proposition</th>"
            "<th>Primary Tone</th>"
            "<th>Promo Type</th>"
            "<th>Sent Volume</th>"
            "<th>Open Rate</th>"
            "</tr></thead>"
            "<tbody>"
        )
        body_rows = []
        for r in rows:
            or_val = r.get("open_rate", 0)
            or_fmt = f"{float(or_val) * 100:.3f}%" if isinstance(or_val, (int, float)) else str(or_val)
            sc_val = r.get("sent_count")
            sc_fmt = f"{int(sc_val):,}" if isinstance(sc_val, (int, float)) else "—"
            body_rows.append(
                "<tr>"
                f"<td>{r.get('value_proposition', '—')}</td>"
                f"<td>{r.get('primary_tone', '—')}</td>"
                f"<td>{r.get('promo_type', '—')}</td>"
                f"<td>{sc_fmt}</td>"
                f"<td>{or_fmt}</td>"
                "</tr>"
            )
        return header + "".join(body_rows) + "</tbody></table>"

    def _render_winning_combinations(self, ctx: ReportContext) -> str:
        quadrants = ctx.quadrants or {}
        continue_formulas = quadrants.get("Continue", {}).get("winning_formulas", [])
        boost_segments = (
            quadrants.get("Boost", {})
            .get("insights", {})
            .get("suggested_combinations", [])
        )

        if not continue_formulas and not boost_segments:
            return ""

        # Build the ordered list of (label, rows) for tabs
        tabs: list[tuple[str, list[dict]]] = []
        if continue_formulas:
            tabs.append(("General Audience", continue_formulas))
        for seg in boost_segments:
            seg_label = seg.get("user_segment_type", "Unknown Persona")
            combos = seg.get("combinations", [])
            if combos:
                tabs.append((seg_label, combos))

        if not tabs:
            return ""

        # Tab nav buttons
        tab_buttons: list[str] = []
        tab_panels: list[str] = []
        for i, (label, rows) in enumerate(tabs):
            slug = self._slug(label)
            active_cls = " wc-tab-active" if i == 0 else ""
            tab_buttons.append(
                f'<button class="wc-tab{active_cls}" '
                f'data-wc-tab="wc-panel-{slug}" '
                f'onclick="switchWcTab(\'wc-panel-{slug}\')">'
                f"{label}"
                f"</button>"
            )
            panel_active = " wc-panel-active" if i == 0 else ""
            tab_panels.append(
                f'<div id="wc-panel-{slug}" class="wc-panel{panel_active}">'
                + self._combo_table(rows)
                + "</div>"
            )

        return (
            '<div class="wc-section">'
            '<h2 class="subsection-header">Winning Combinations</h2>'
            '<p class="section-disclaimer" style="margin-bottom:var(--spacing-md);">'
            "These are the top-performing message attribute combinations — value proposition, "
            "tone, and promotional type — extracted from your highest open-rate campaigns. "
            "Use them as a data-backed blueprint when planning future push content."
            "</p>"
            '<div class="wc-tab-nav">' + "".join(tab_buttons) + "</div>"
            + "".join(tab_panels)
            + "</div>"
        )

    @staticmethod
    def _wc_tab_js() -> str:
        return """
function switchWcTab(panelId) {
    document.querySelectorAll('.wc-tab').forEach(function(btn) {
        btn.classList.toggle('wc-tab-active', btn.getAttribute('data-wc-tab') === panelId);
    });
    document.querySelectorAll('.wc-panel').forEach(function(p) {
        p.classList.toggle('wc-panel-active', p.id === panelId);
    });
}

function copyScsInsights(btn) {
    var section = btn.closest('.scs-section');
    var cards = section.querySelectorAll('.scs-card');
    var lines = [];
    cards.forEach(function(card) {
        var titleEl = card.querySelector('.scs-title');
        var indicator = titleEl.querySelector('.scs-indicator');
        var title = titleEl.textContent.replace(indicator ? indicator.textContent : '', '').trim();
        var descriptor = (card.querySelector('.scs-descriptor') || {}).textContent || '';
        descriptor = descriptor.trim();
        lines.push(title + (descriptor ? ' (' + descriptor + ')' : '') + ':');
        card.querySelectorAll('.scs-list li').forEach(function(li) {
            var text = li.textContent.trim();
            if (text) lines.push('- ' + text);
        });
        lines.push('');
    });
    var text = lines.join('\\n').trim();
    navigator.clipboard.writeText(text).then(function() {
        var origHTML = btn.innerHTML;
        btn.textContent = 'Copied!';
        btn.disabled = true;
        setTimeout(function() { btn.innerHTML = origHTML; btn.disabled = false; }, 2000);
    });
}
"""

    # ── leaderboard ──────────────────────────────────────────────────

    def _render_leaderboard(
        self, ctx: ReportContext, analysis_month: str = "", prev_month: str = ""
    ) -> str:
        """Delegate to existing _generate_leaderboard_html during migration."""
        bm = ctx.benchmarking
        if not bm or not bm.get("leaderboard"):
            return ""

        from ...report_writer_agent import ReportWriterAgent

        writer = ReportWriterAgent.__new__(ReportWriterAgent)
        return writer._generate_leaderboard_html(bm, analysis_month, prev_month)
