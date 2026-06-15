from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from langchain_core.prompts import ChatPromptTemplate

from app.apps.non_chat.comms_compass.config import InsightsSynthesisAgentConfig
from app.apps.non_chat.comms_compass.report.report_config import (
    BOOST_TOP_N_WINNING_COMBOS_PER_SEGMENT,
    CONTINUE_TOP_N_WINNING_COMBOS,
)


class ReportWriterAgent:
    def __init__(
        self,
        comms_engagement_insights: dict[str, Any],
        content_insights: dict[str, Any],
        open_rate_chart_monthly: str,
        stc_chart_monthly: str,
        open_rate_mom_table: str,
        stc_mom_table: str,
        scatter_plot_chart: str,
        open_rate_chart_monthly_alt: str = "",
        stc_chart_monthly_alt: str = "",
        country: str = "",
        vertical: str = "",
        product_offering: str = "",
        analysis_start_date: str = "",
        analysis_end_date: str = "",
        content_data_status: str = "full",
        content_count: int = 0,
        quadrant_analysis_df: Any = None,
        content_date_range: str = "",
        benchmarking: dict[str, Any] | None = None,
    ):
        self.comms_engagement_insights = comms_engagement_insights
        self.content_insights = content_insights
        self.open_rate_chart_monthly = open_rate_chart_monthly
        self.stc_chart_monthly = stc_chart_monthly
        self.open_rate_mom_table = open_rate_mom_table
        self.stc_mom_table = stc_mom_table
        self.scatter_plot_chart = scatter_plot_chart
        self.open_rate_chart_monthly_alt = open_rate_chart_monthly_alt
        self.stc_chart_monthly_alt = stc_chart_monthly_alt
        self.country = country
        self.vertical = vertical
        self.product_offering = product_offering
        self.analysis_start_date = analysis_start_date
        self.analysis_end_date = analysis_end_date
        self.content_data_status = content_data_status
        self.content_count = content_count
        self.quadrant_analysis_df = quadrant_analysis_df
        self.content_date_range = content_date_range
        self.benchmarking = benchmarking or {}

    def generate_report(self) -> dict[str, Any]:
        try:
            template_path = Path(__file__).parent / "templates" / "report_template.html"
            with open(template_path, encoding="utf-8") as f:
                template = f.read()

            country_flag = self._get_country_flag(self.country)

            comms_data = self.comms_engagement_insights
            open_rate_data = comms_data.get("open_rate", {})
            stc_data = comms_data.get("stc", {})
            content_variety_data = comms_data.get("content_variety", {})
            volume_metrics = comms_data.get("volume_metrics", {})
            what_this_means = comms_data.get("what_this_means", "")

            content_data = self.content_insights
            key_takeaway = content_data.get("key_takeaway", "")
            quadrants = content_data.get("quadrants", {})
            executive_summary_insights = content_data.get("executive_summary", {})

            continue_count = quadrants.get("Continue", {}).get("count", 0)
            amplify_count = quadrants.get("Amplify", {}).get("count", 0)
            boost_count = quadrants.get("Boost", {}).get("count", 0)
            deprioritise_count = quadrants.get("Deprioritise", {}).get("count", 0)

            if self.quadrant_analysis_df is not None and hasattr(self.quadrant_analysis_df, "__len__"):
                total_content_analyzed = len(self.quadrant_analysis_df)
            else:
                total_content_analyzed = continue_count + amplify_count + boost_count + deprioritise_count

            analysis_month = ""
            if self.analysis_end_date:
                try:
                    from datetime import datetime
                    end_date = datetime.strptime(self.analysis_end_date, "%Y-%m-%d")
                    analysis_month = end_date.strftime("%B %Y")
                except Exception:
                    analysis_month = self.analysis_end_date

            if (self.content_date_range and
                isinstance(self.content_date_range, str) and
                self.content_date_range.strip() and
                self.content_date_range.strip() != "the available period"):
                content_lookback_period = self.content_date_range.strip()
            else:
                content_lookback_period = "the available period"

            content_data_status_section = self._generate_content_data_status_section()
            executive_summary = self._generate_executive_summary(
                open_rate_data, stc_data, content_variety_data,
                continue_count, amplify_count, boost_count, deprioritise_count,
                executive_summary_insights,
                analysis_month=analysis_month,
                volume_metrics=volume_metrics,
                benchmarking=self.benchmarking,
            )

            scatter_plot_html = ""
            outlier_note_html = ""
            if self.content_data_status == "full":
                scatter_plot_html = self._embed_plotly_chart(self.scatter_plot_chart, height=725)
                outlier_note_html = f"""
<div class="disclaimer" style="margin-top: 15px; padding: 12px 16px; background: #f0f4ff; border-left: 4px solid #a855f7; border-radius: 4px; font-size: 0.9625rem; color: #555;">
    <strong>Note:</strong> The Open Rate Threshold is based on the overall open rate of all <strong>{self.vertical}</strong> content whereas the Sent Threshold is based on the median sent volume of all <strong>{self.vertical}</strong> content. In addition, content with very low sent volume (bottom 10% of all {self.vertical} content) has been excluded from this analysis to ensure meaningful insights.
</div>
"""

            filled_template = template.format(
                executive_summary_html=executive_summary["html"],
                country_name=self.country,
                country_flag=country_flag,
                product_offering=self.product_offering,
                vertical=self.vertical,
                analysis_month=analysis_month,
                content_lookback_period=content_lookback_period,
                analysis_period=f"{self.analysis_start_date} to {self.analysis_end_date}",
                open_rate_current=open_rate_data.get("current_value", "N/A"),
                open_rate_mom_trend=open_rate_data.get("mom_trend", "N/A"),
                open_rate_narrative=open_rate_data.get("narrative", ""),
                open_rate_chart_monthly=self._embed_plotly_chart(self.open_rate_chart_monthly),
                open_rate_mom_table=self.open_rate_mom_table or "",
                stc_current=stc_data.get("current_value", "N/A"),
                stc_mom_trend=stc_data.get("mom_trend", "N/A"),
                stc_narrative=stc_data.get("narrative", ""),
                stc_chart_monthly=self._embed_plotly_chart(self.stc_chart_monthly),
                stc_mom_table=self.stc_mom_table or "",
                open_rate_chart_monthly_alt=(
                    self._embed_plotly_chart(self.open_rate_chart_monthly_alt, height=600)
                    if self.open_rate_chart_monthly_alt
                    else ""
                ),
                stc_chart_monthly_alt=(
                    self._embed_plotly_chart(self.stc_chart_monthly_alt, height=600)
                    if self.stc_chart_monthly_alt
                    else ""
                ),
                unique_content_count=content_variety_data.get("unique_count", "N/A"),
                content_variety_narrative=content_variety_data.get("narrative", ""),
                total_content_analyzed=total_content_analyzed,
                continue_count=continue_count,
                amplify_count=amplify_count,
                boost_count=boost_count,
                deprioritise_count=deprioritise_count,
                key_takeaway=key_takeaway,
                scatter_plot_chart=scatter_plot_html,
                content_data_status_section=content_data_status_section,
                outlier_note_section=outlier_note_html,
                continue_top_templates_table=self._generate_quadrant_table(quadrants.get("Continue", {}), "Continue"),
                continue_insights=self._generate_insights_section(quadrants.get("Continue", {}), "Continue"),
                continue_recommendations=self._generate_recommendations_section(quadrants.get("Continue", {})),
                continue_winning_formulas=self._generate_winning_formulas_table(quadrants.get("Continue", {})),

                amplify_top_templates_table=self._generate_quadrant_table(quadrants.get("Amplify", {}), "Amplify"),
                amplify_insights=self._generate_insights_section(quadrants.get("Amplify", {}), "Amplify"),
                amplify_recommendations=self._generate_recommendations_section(quadrants.get("Amplify", {})),

                boost_underperforming_templates_table=self._generate_quadrant_table(quadrants.get("Boost", {}), "Boost"),
                boost_insights=self._generate_insights_section(quadrants.get("Boost", {}), "Boost"),
                boost_recommendations=self._generate_recommendations_section(quadrants.get("Boost", {})),

                deprioritise_underperforming_templates_table=self._generate_quadrant_table(quadrants.get("Deprioritise", {}), "Deprioritise"),
                deprioritise_insights=self._generate_insights_section(quadrants.get("Deprioritise", {}), "Deprioritise"),
                deprioritise_recommendations=self._generate_recommendations_section(quadrants.get("Deprioritise", {})),
            )

            charts = {
                "open_rate_trend_monthly": self.open_rate_chart_monthly,
                "stc_trend_monthly": self.stc_chart_monthly,
                "open_rate_mom_table": self.open_rate_mom_table,
                "stc_mom_table": self.stc_mom_table,
                "content_performance_scatter": self.scatter_plot_chart,
            }

            return {
                "final_report_html": filled_template,
                "executive_summary_html": executive_summary["html"],
                "executive_summary_structured": executive_summary["structured"],
                "charts": charts,
            }

        except Exception as e:
            error_html = f"""
            <div style="padding: 2rem; background: #fee; border: 1px solid #c00; border-radius: 4px;">
                <h2 style="color: #c00;">Report Generation Error</h2>
                <p>An error occurred while generating the report: {e!s}</p>
            </div>
            """
            return {
                "final_report_html": error_html,
                "charts": {},
            }

    def _generate_content_data_status_section(self) -> str:
        """
        Generate HTML section based on content data status.

        Returns:
            HTML string for:
            - 'insufficient': Warning message that analysis cannot be performed
            - 'limited': Warning message that insights may not be statistically significant
            - 'full': Empty string (no warning needed)
        """
        if self.content_data_status == "insufficient":
            return f"""
            <div class="insufficient-data-warning" style="
                padding: 30px;
                background: linear-gradient(135deg, #fff5f5 0%, #fed7d7 100%);
                border: 2px solid #fc8181;
                border-radius: 12px;
                text-align: center;
                margin: 20px 0;
            ">
                <div style="font-size: 3rem; margin-bottom: 15px;">📊</div>
                <h3 style="color: #c53030; margin: 0 0 10px 0; font-size: 1.3rem;">Insufficient Data for Content Analysis</h3>
                <p style="color: #742a2a; margin: 0 0 15px 0; font-size: 1rem;">
                    Only <strong>{self.content_count}</strong> content piece(s) found for <strong>{self.product_offering}</strong> in the selected period.
                </p>
                <p style="color: #742a2a; margin: 0; font-size: 0.95rem;">
                    A minimum of <strong>3 content pieces</strong> is required for analysis, and <strong>10+ content pieces</strong> is recommended for statistically meaningful insights.
                </p>
            </div>
            """
        if self.content_data_status == "limited":
            return ""
        return ""

    def _get_country_flag(self, country: str) -> str:
        flag_map = {
            "Malaysia": "🇲🇾",
            "Singapore": "🇸🇬",
            "Thailand": "🇹🇭",
            "Indonesia": "🇮🇩",
            "Philippines": "🇵🇭",
            "Vietnam": "🇻🇳",
        }
        return flag_map.get(country, "🌏")

    def _embed_plotly_chart(self, chart_json: str, height: int = 325) -> str:
        """
        Embed a Plotly chart as inline HTML with JavaScript.

        Args:
            chart_json: JSON string of the Plotly chart
            height: Height in pixels for the chart container (default: 325, scaled with report layout)
        """
        if not chart_json:
            return '<div style="padding: 1rem; background: #f8f9fa; border-radius: 4px; text-align: center; color: #666;">Chart not available</div>'

        # Generate unique ID for this chart
        import hashlib
        chart_id = f"chart-{hashlib.md5(chart_json.encode()).hexdigest()[:8]}"

        return f"""
        <div id="{chart_id}" style="width: 100%; height: {height}px; min-height: {height}px;"></div>
        <script type="application/json" data-chart="{chart_id}">
        {chart_json}
        </script>
        <script>
        (function() {{
            function renderChart() {{
                try {{
                    if (typeof Plotly === 'undefined') {{
                        console.error('Plotly is not loaded yet for chart {chart_id}');
                        setTimeout(renderChart, 100);
                        return;
                    }}
                    var chartDataElement = document.querySelector('script[data-chart="{chart_id}"]');
                    if (!chartDataElement) {{
                        console.error('Chart data element not found for {chart_id}');
                        return;
                    }}
                    var chartData = JSON.parse(chartDataElement.textContent);
                    Plotly.newPlot('{chart_id}', chartData.data, chartData.layout, {{responsive: true, displayModeBar: false}});
                }} catch (e) {{
                    console.error('Error rendering chart {chart_id}:', e);
                }}
            }}

            if (document.readyState === 'loading') {{
                document.addEventListener('DOMContentLoaded', renderChart);
            }} else {{
                renderChart();
            }}
        }})();
        </script>
        """

    def _generate_quadrant_table(self, quadrant_data: dict, quadrant_name: str = "") -> str:
        """
        Generate interactive sortable HTML table for quadrant templates using DataTables.js.
        Handles both:
        1. NEW format: templates (from new quadrant agents with sent_count field)
        2. OLD format: templates_data (with sent_volume field)
        """
        quadrant_colors = {
            "Amplify": "linear-gradient(135deg, #3498db 0%, #2980b9 100%)",
            "Boost": "linear-gradient(135deg, #f39c12 0%, #e67e22 100%)",
            "Continue": "linear-gradient(135deg, #4caf50 0%, #2e7d32 100%)",
            "Deprioritise": "linear-gradient(135deg, #e74c3c 0%, #c0392b 100%)"
        }
        header_gradient = quadrant_colors.get(quadrant_name, "linear-gradient(135deg, #9333ea 0%, #a855f7 100%)")

        templates = quadrant_data.get("templates", [])
        if not templates:
            templates = quadrant_data.get("templates_data", [])

        if not templates:
            return '<p style="color: #666; font-style: italic;">No templates available for this quadrant.</p>'

        rows_html = []
        for template in templates:
            template_id = template.get("template_id", "N/A")
            if template_id in [None, "", "None", "nan"]:
                template_id = "N/A"
            else:
                template_id = str(template_id).replace(", ", "<br>")

            push_title = template.get("push_title", "N/A")
            if push_title in [None, "", "None", "nan"]:
                push_title = "N/A"

            push_message = template.get("push_message", "N/A")
            if push_message in [None, "", "None", "nan"]:
                push_message = "N/A"

            sent_volume = template.get("sent_count", template.get("sent_volume", 0))
            try:
                sent_volume_str = f"{float(sent_volume):,.0f}"
            except Exception:
                sent_volume_str = "0"

            open_rate = template.get("open_rate", 0)
            try:
                open_rate_str = f"{float(open_rate):.3%}"
            except Exception:
                open_rate_str = "0.000%"

            rows_html.append(f"""
                <tr>
                    <td style="max-width: 100px; white-space: normal; word-wrap: break-word;">{template_id}</td>
                    <td style="max-width: 200px; white-space: normal; word-wrap: break-word;">{push_title}</td>
                    <td style="max-width: 400px; white-space: normal; word-wrap: break-word;">{push_message}</td>
                    <td style="white-space: nowrap;">{sent_volume_str}</td>
                    <td style="white-space: nowrap;">{open_rate_str}</td>
                </tr>
            """)

        import random
        table_id = f"datatable_{random.randint(1000, 9999)}"

        th_bg_colors = {
            "Amplify": "#e3f2fd",
            "Boost": "#fff3e0",
            "Continue": "#e8f5e9",
            "Deprioritise": "#ffebee"
        }
        th_bg = th_bg_colors.get(quadrant_name, "#f8f9fa")

        return f"""
        <div style="margin-bottom: 1.5rem;">
            <div style="
                background: {header_gradient};
                color: white;
                padding: 1rem 1.25rem;
                border-radius: 12px 12px 0 0;
                font-weight: 700;
                font-size: 1.1rem;
                display: flex;
                align-items: center;
                gap: 0.5rem;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            ">
                📋 Past Content
            </div>
            <div style="
                background: white;
                border: 1px solid #e0e0e0;
                border-top: none;
                border-radius: 0 0 12px 12px;
                padding: 1.5rem;
                box-shadow: 0 2px 8px rgba(0,0,0,0.05);
            ">
                <div style="width: 100%; overflow-x: auto;">
                    <style>
                        #{table_id} thead th {{
                            background: {th_bg} !important;
                            color: #2c3e50 !important;
                            padding: 12px 8px !important;
                            text-align: left !important;
                            font-weight: 600 !important;
                            border-bottom: 2px solid #ddd !important;
                        }}
                    </style>
                    <table id="{table_id}" class="display" style="width: 100%; border-collapse: collapse; font-size: 14px;">
                        <thead>
                            <tr>
                                <th style="width: 25%;">Template ID</th>
                                <th style="width: 20%;">Push Title</th>
                                <th style="width: 37%;">Push Message</th>
                                <th style="width: 9%;">Sent Volume</th>
                                <th style="width: 9%;">Open Rate</th>
                            </tr>
                        </thead>
                        <tbody>
                            {''.join(rows_html)}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
        """

    def _generate_insights_section(self, quadrant_data: dict, quadrant_name: str = "") -> str:
        """
        Generate HTML for diagnostic insights section based on quadrant type.
        Handles both:
        1. NEW quadrant agent format: insights as a string (LLM narrative)
        2. OLD format: insights as a dict with success_patterns, problems_identified, etc.
        """
        insights = quadrant_data.get("insights", {})
        summary = quadrant_data.get("summary", "")

        # Check if we have insights
        if not insights:
            return ""  # Return empty string instead of "No insights available"

        # NEW FORMAT: If insights is a string (from new quadrant agents), render as narrative text
        if isinstance(insights, str):
            # Skip rendering if insights is an empty string
            if not insights.strip():
                return ""

            # Convert markdown-style formatting to HTML
            insights_html = insights.replace("\n\n", "</p><p>").replace("\n", "<br>")
            insights_html = insights_html.replace("### ", "<h4>").replace("**", "<strong>").replace("</strong>:", ":</strong>")

            return f"""
            <div style="color: #555; line-height: 1.6; padding: 1rem; background: #f8f9fa; border-radius: 8px; border-left: 4px solid #a855f7;">
                <p>{insights_html}</p>
            </div>
            """

        # Common table styles
        table_style = """
            width: 100%;
            border-collapse: collapse;
            font-size: 0.9rem;
            margin-bottom: 1rem;
            background: white;
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        """

        th_style_success = "background: linear-gradient(135deg, #27ae60 0%, #2ecc71 100%); color: white; padding: 0.75rem; text-align: left; font-weight: 600; font-size: calc(0.85rem - 0.25rem);"
        th_style_warning = "background: linear-gradient(135deg, #e67e22 0%, #f39c12 100%); color: white; padding: 0.75rem; text-align: left; font-weight: 600; font-size: calc(0.85rem - 0.25rem);"
        th_style_danger = "background: linear-gradient(135deg, #c0392b 0%, #e74c3c 100%); color: white; padding: 0.75rem; text-align: left; font-weight: 600; font-size: calc(0.85rem - 0.25rem);"
        th_style_info = "background: linear-gradient(135deg, #9333ea 0%, #a855f7 100%); color: white; padding: 0.75rem; text-align: left; font-weight: 600; font-size: calc(0.85rem - 0.25rem);"

        td_style = "padding: 0.75rem; border-bottom: 1px solid #eee; vertical-align: top;"

        def render_patterns_table(patterns: list, header_style: str, title: str, icon: str, show_recommendation: bool = True) -> str:
            """Render success patterns, problems, or anti-patterns as a table."""
            if not patterns:
                return ""

            rows = ""
            for pattern in patterns:
                if isinstance(pattern, dict):
                    # Handle both old and new field names
                    name = pattern.get("pattern", pattern.get("problem", pattern.get("factor", pattern.get("issue", pattern.get("reason", "N/A")))))

                    # Handle explanation/what_works field names
                    explanation = pattern.get("explanation", pattern.get("what_works", ""))

                    # Handle examples (new: array, old: single string)
                    examples = pattern.get("examples_from_content", pattern.get("examples", []))
                    if not examples:
                        old_example = pattern.get("example", "")
                        examples = [old_example] if old_example else []

                    # Build examples HTML
                    examples_html = ""
                    if examples:
                        example_items = "".join([f'<li style="margin-bottom: 0.25rem;">"{ex}"</li>' for ex in examples[:3]])  # Show max 3
                        examples_html = f'<div style="color: #a855f7; font-size: 0.85em; margin-top: 0.5rem;"><strong>💬 Examples:</strong><ul style="margin: 0.25rem 0 0 1rem; padding: 0;">{example_items}</ul></div>'

                    # Handle recommendation/fix_suggestion/lesson/how_to_replicate/how_to_apply
                    recommendation = pattern.get("recommendation", pattern.get("fix_suggestion", pattern.get("lesson", pattern.get("how_to_replicate", pattern.get("how_to_apply", "")))))
                    rec_html = ""
                    if recommendation and show_recommendation:
                        rec_html = f'<div style="color: #2e7d32; font-size: 0.85em; margin-top: 0.5rem; background: #e8f5e9; padding: 0.5rem; border-radius: 4px;"><strong>💡 How to Replicate:</strong> {recommendation}</div>'

                    rows += f"""
                    <tr>
                        <td style="{td_style} font-weight: 600; width: 22%; color: #333;">{name}</td>
                        <td style="{td_style} color: #555;">{explanation}{examples_html}{rec_html}</td>
                    </tr>
                    """

            return f"""
            <div style="margin-bottom: 1.25rem;">
                <table style="{table_style}">
                    <thead>
                        <tr>
                            <th colspan="2" style="{header_style}">{icon} {title}</th>
                        </tr>
                        <tr style="background: #f8f9fa;">
                            <th style="padding: 0.5rem 0.75rem; text-align: left; font-weight: 600; font-size: 0.8rem; color: #666; width: 22%;">Pattern</th>
                            <th style="padding: 0.5rem 0.75rem; text-align: left; font-weight: 600; font-size: 0.8rem; color: #666;">What Works & How to Replicate</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows}
                    </tbody>
                </table>
            </div>
            """

        def render_elements_table(elements: dict, header_style: str, title: str, is_success: bool = True) -> str:
            """Render winning_elements or failing_elements as a table."""
            if not elements or not isinstance(elements, dict):
                return ""

            rows = ""
            element_types = [
                ("value_propositions", "avoid_these_value_propositions", "Value Propositions"),
                ("tones", "avoid_these_tones", "Tones"),
                ("cta_styles", "avoid_these_cta_styles", "CTA Styles"),
                ("weak_value_propositions", None, "Weak Value Propositions"),
                ("ineffective_tones", None, "Ineffective Tones"),
                ("cta_issues", None, "CTA Issues"),
            ]

            for success_key, avoid_key, label in element_types:
                items = elements.get(success_key, []) or elements.get(avoid_key, []) if avoid_key else elements.get(success_key, [])
                if items:
                    if isinstance(items, list):
                        items_str = ", ".join(items)
                    else:
                        items_str = str(items)

                    icon = "✓" if is_success else "✗"
                    rows += f"""
                    <tr>
                        <td style="{td_style} font-weight: 500; color: #333;">{label}</td>
                        <td style="{td_style} color: #555;">{icon} {items_str}</td>
                    </tr>
                    """

            if not rows:
                return ""

            return f"""
            <div style="margin-bottom: 1.25rem;">
                <table style="{table_style}">
                    <thead>
                        <tr>
                            <th colspan="2" style="{header_style}">{title}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows}
                    </tbody>
                </table>
            </div>
            """

        def render_rewrite_suggestions(suggestions: list, header_style: str) -> str:
            """Render rewrite suggestions for Boost quadrant."""
            if not suggestions:
                return ""

            rows = ""
            for idx, suggestion in enumerate(suggestions, 1):
                if isinstance(suggestion, dict):
                    original = suggestion.get("original", "N/A")
                    suggested = suggestion.get("suggested", "N/A")

                    rows += f"""
                    <tr>
                        <td style="{td_style} color: #c0392b; font-style: italic; width: 45%;">❌ {original}</td>
                        <td style="{td_style} color: #27ae60; font-weight: 500; width: 45%;">✓ {suggested}</td>
                    </tr>
                    """

            if not rows:
                return ""

            return f"""
            <div style="margin-bottom: 1.25rem;">
                <table style="{table_style}">
                    <thead>
                        <tr>
                            <th colspan="2" style="{header_style}">✏️ Suggested Rewrites</th>
                        </tr>
                        <tr style="background: #f8f9fa;">
                            <th style="padding: 0.5rem 0.75rem; text-align: left; font-weight: 600; font-size: 0.8rem; color: #666; width: 45%;">Original (Underperforming)</th>
                            <th style="padding: 0.5rem 0.75rem; text-align: left; font-weight: 600; font-size: 0.8rem; color: #666; width: 45%;">Suggested Improvement</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows}
                    </tbody>
                </table>
            </div>
            """

        def render_scale_up_opportunities(opportunities: list, header_style: str) -> str:
            """Render scale-up opportunities for Amplify quadrant (high-potential content to scale)."""
            if not opportunities:
                return ""

            # Create compact rows for each opportunity
            rows_html = ""
            for idx, opp in enumerate(opportunities, 1):
                if isinstance(opp, dict):
                    title = opp.get("push_title", "N/A")
                    message = opp.get("push_message", "N/A")
                    sent_count = opp.get("sent_count", 0)
                    open_rate = opp.get("open_rate", 0)

                    # Format numbers nicely
                    sent_formatted = f"{int(sent_count):,}"
                    open_rate_formatted = f"{open_rate:.2%}"

                    rows_html += f"""
                    <div style="
                        background: white;
                        border: 1px solid #e0e0e0;
                        border-radius: 8px;
                        padding: 1rem;
                        margin-bottom: 0.75rem;
                        display: flex;
                        gap: 1rem;
                        align-items: stretch;
                    ">
                        <!-- Metrics Section (Left) -->
                        <div style="
                            display: flex;
                            flex-direction: column;
                            gap: 0.75rem;
                            min-width: 120px;
                            padding-right: 1rem;
                            border-right: 2px solid #e3f2fd;
                        ">
                            <div>
                                <div style="color: #888; font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 0.25rem;">
                                    📨 Sent
                                </div>
                                <div style="color: #3498db; font-size: 1.1rem; font-weight: 700;">
                                    {sent_formatted}
                                </div>
                            </div>
                            <div>
                                <div style="color: #888; font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 0.25rem;">
                                    📊 Open Rate
                                </div>
                                <div style="color: #3498db; font-size: 1.1rem; font-weight: 700;">
                                    {open_rate_formatted}
                                </div>
                            </div>
                        </div>

                        <!-- Content Section (Right) -->
                        <div style="flex: 1; display: flex; flex-direction: column; min-width: 0;">
                            <!-- Title Row -->
                            <div style="
                                display: flex;
                                align-items: flex-start;
                                gap: 1rem;
                                margin-bottom: 0.75rem;
                            ">
                                <div style="
                                    color: #888;
                                    font-size: 0.7rem;
                                    text-transform: uppercase;
                                    letter-spacing: 0.5px;
                                    width: 60px;
                                    flex-shrink: 0;
                                    padding-top: 0.5rem;
                                ">TITLE</div>
                                <div id="title_{idx}" style="
                                    flex: 1;
                                    color: #2c3e50;
                                    font-size: 0.9rem;
                                    line-height: 1.4;
                                    padding: 0.5rem 0.75rem;
                                    background: #f8f9fa;
                                    border-radius: 4px;
                                    border-left: 3px solid #3498db;
                                    user-select: all;
                                    -webkit-user-select: all;
                                    -moz-user-select: all;
                                    -ms-user-select: all;
                                ">{title}</div>
                                <button onclick="var btn=this; navigator.clipboard.writeText(document.getElementById('title_{idx}').textContent); btn.innerHTML='✓'; setTimeout(()=>btn.innerHTML='<svg width=\\'14\\' height=\\'14\\' viewBox=\\'0 0 16 16\\' fill=\\'currentColor\\'><path d=\\'M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z\\'/><path d=\\'M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z\\'/></svg>', 1500);" style="
                                    background: transparent;
                                    color: #666;
                                    border: none;
                                    padding: 0.5rem;
                                    cursor: pointer;
                                    transition: color 0.2s;
                                    line-height: 1;
                                    display: flex;
                                    align-items: center;
                                    justify-content: center;
                                    flex-shrink: 0;
                                " onmouseover="this.style.color='#333'" onmouseout="this.style.color='#666'"><svg width='14' height='14' viewBox='0 0 16 16' fill='currentColor'><path d='M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z'/><path d='M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z'/></svg></button>
                            </div>

                            <!-- Message Row -->
                            <div style="
                                display: flex;
                                align-items: flex-start;
                                gap: 1rem;
                            ">
                                <div style="
                                    color: #888;
                                    font-size: 0.7rem;
                                    text-transform: uppercase;
                                    letter-spacing: 0.5px;
                                    width: 60px;
                                    flex-shrink: 0;
                                    padding-top: 0.5rem;
                                ">MESSAGE</div>
                                <div id="message_{idx}" style="
                                    flex: 1;
                                    color: #555;
                                    font-size: 0.9rem;
                                    line-height: 1.5;
                                    padding: 0.5rem 0.75rem;
                                    background: #f8f9fa;
                                    border-radius: 4px;
                                    border-left: 3px solid #3498db;
                                    user-select: all;
                                    -webkit-user-select: all;
                                    -moz-user-select: all;
                                    -ms-user-select: all;
                                ">{message}</div>
                                <button onclick="var btn=this; navigator.clipboard.writeText(document.getElementById('message_{idx}').textContent); btn.innerHTML='✓'; setTimeout(()=>btn.innerHTML='<svg width=\\'14\\' height=\\'14\\' viewBox=\\'0 0 16 16\\' fill=\\'currentColor\\'><path d=\\'M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z\\'/><path d=\\'M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z\\'/></svg>', 1500);" style="
                                    background: transparent;
                                    color: #666;
                                    border: none;
                                    padding: 0.5rem;
                                    cursor: pointer;
                                    transition: color 0.2s;
                                    line-height: 1;
                                    display: flex;
                                    align-items: center;
                                    justify-content: center;
                                    flex-shrink: 0;
                                " onmouseover="this.style.color='#333'" onmouseout="this.style.color='#666'"><svg width='14' height='14' viewBox='0 0 16 16' fill='currentColor'><path d='M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z'/><path d='M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z'/></svg></button>
                            </div>
                        </div>
                    </div>
                    """

            return f"""
            <div style="margin-bottom: 1.5rem;">
                <div style="
                    background: linear-gradient(135deg, #3498db 0%, #2980b9 100%);
                    color: white;
                    padding: 1rem 1.25rem;
                    border-radius: 12px 12px 0 0;
                    font-weight: 700;
                    font-size: 1.1rem;
                    display: flex;
                    align-items: center;
                    gap: 0.5rem;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                ">
                    🚀 High-Potential Content to Scale Up
                </div>
                <div style="
                    padding: 1.25rem;
                    background: white;
                    border: 2px solid #e3f2fd;
                    border-top: none;
                    border-radius: 0 0 12px 12px;
                ">
                    <p style="
                        color: #555;
                        margin: 0 0 1rem 0;
                        padding: 0.75rem;
                        background: #e3f2fd;
                        border-radius: 8px;
                        font-size: 0.95rem;
                        line-height: 1.5;
                    ">
                        📈 These historical messages have shown high potential but we've not been sending enough. Marketers should <strong>send more of these exact messages</strong> to maximize their impact and reach a wider audience.
                    </p>
                    {rows_html}
                </div>
            </div>
            """

        def render_key_lessons(lessons: list, header_style: str) -> str:
            """Render key lessons as a styled list."""
            if not lessons:
                return ""

            items = "".join([f'<li style="margin-bottom: 0.5rem; padding-left: 0.5rem;">{lesson}</li>' for lesson in lessons])

            return f"""
            <div style="margin-bottom: 1.25rem; padding: 1rem; background: #fce4ec; border-radius: 8px; border-left: 4px solid #e91e63;">
                <div style="font-weight: 600; color: #c2185b; margin-bottom: 0.5rem;">📝 Key Lessons to Remember</div>
                <ul style="margin: 0; padding-left: 1.5rem; color: #555;">
                    {items}
                </ul>
            </div>
            """

        def render_suggested_combinations(combinations: list) -> str:
            """Render suggested combinations for Boost quadrant (content improvement suggestions by segment).
            Format:
            - When GENERATE_AI_CONTENT=True: Left column shows attributes, right column shows variants
            - When GENERATE_AI_CONTENT=False: Full-width grid layout (left to right, multiple rows)"""
            if not combinations:
                return ""

            # Check if any combinations have variants (AI content generated)
            has_variants = any(
                combo.get("variants", [])
                for segment_data in combinations
                if isinstance(segment_data, dict)
                for combo in segment_data.get("combinations", [])
            )

            tab_buttons = []
            tab_panels = []
            max_combos_count = 0
            for segment_data in combinations:
                if isinstance(segment_data, dict):
                    segment_type = segment_data.get("user_segment_type", "N/A")
                    segment_combos = segment_data.get("combinations", [])

                    if not segment_combos:
                        continue

                    # Sort by open rate (descending) and limit to BOOST_TOP_N_WINNING_COMBOS_PER_SEGMENT when no variants
                    if not has_variants:
                        boost_top_count_config = BOOST_TOP_N_WINNING_COMBOS_PER_SEGMENT
                        segment_combos = sorted(segment_combos, key=lambda x: x.get("open_rate", 0), reverse=True)[:boost_top_count_config]
                        # Track maximum count across segments
                        max_combos_count = max(max_combos_count, len(segment_combos))

                    # Build combination cards for this segment
                    if not has_variants:
                        # Table layout: header + rows
                        table_rows = []
                        for combo_idx, combo in enumerate(segment_combos, 1):
                            if isinstance(combo, dict):
                                value_prop = combo.get("value_proposition", "N/A")
                                tone = combo.get("primary_tone", "N/A")
                                promo = combo.get("promo_type", "N/A")
                                open_rate = combo.get("open_rate", 0)
                                open_rate_formatted = f"{open_rate:.3%}"
                                sent_count = combo.get("sent_count", 0)
                                sent_formatted = f"{int(sent_count):,}"

                                table_rows.append(f"""
                                <tr>
                                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{value_prop}</td>
                                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{tone}</td>
                                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{promo}</td>
                                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{sent_formatted}</td>
                                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{open_rate_formatted}</td>
                                </tr>
                                """)

                        table_id_boost = f"boost_table_{segment_type.replace(' ', '_').replace('-', '_')}_{abs(hash(segment_type)) % 10000}"
                        combo_cards_html = f"""
                        <div style="width: 100%; overflow-x: auto;">
                            <style>
                                #{table_id_boost} thead th {{
                                    background: #fff3e0 !important;
                                    color: #2c3e50 !important;
                                    padding: 12px 8px !important;
                                    text-align: center !important;
                                    font-weight: 600 !important;
                                    border-bottom: 2px solid #ddd !important;
                                }}
                                #{table_id_boost} thead th:nth-child(4),
                                #{table_id_boost} thead th:nth-child(5) {{
                                    text-align: center !important;
                                }}
                                #{table_id_boost} tbody td {{
                                    text-align: center !important;
                                    padding: 12px 8px !important;
                                }}
                                #{table_id_boost} tbody td:nth-child(4),
                                #{table_id_boost} tbody td:nth-child(5) {{
                                    text-align: center !important;
                                }}
                            </style>
                            <table id="{table_id_boost}" class="display" style="width: 100%; border-collapse: collapse; font-size: 13px;">
                                <thead>
                                    <tr>
                                        <th style="width: 22%; text-align: center;">Value Proposition</th>
                                        <th style="width: 15%; text-align: center;">Tone</th>
                                        <th style="width: 18%; text-align: center;">Promo Type</th>
                                        <th style="width: 22.5%; text-align: center;">Sent Volume</th>
                                        <th style="width: 22.5%; text-align: center;">Open Rate</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {''.join(table_rows)}
                                </tbody>
                            </table>
                        </div>
                        """
                    else:
                        # Original card layout when variants exist
                        combo_cards_html = ""
                        for combo_idx, combo in enumerate(segment_combos, 1):
                            if isinstance(combo, dict):
                                value_prop = combo.get("value_proposition", "N/A")
                                tone = combo.get("primary_tone", "N/A")
                                promo = combo.get("promo_type", "N/A")
                                open_rate = combo.get("open_rate", 0)
                                open_rate_formatted = f"{open_rate:.3%}"
                                sent_count = combo.get("sent_count", 0)
                                sent_formatted = f"{int(sent_count):,}"
                                variants = combo.get("variants", [])

                            # Build variants HTML (similar to Continue format) OR winning formula summary
                            variants_html = ""
                            if variants:
                                # AI-generated content variants exist
                                for v_idx, variant in enumerate(variants, 1):
                                    if isinstance(variant, dict):
                                        v_title = variant.get("push_title", "N/A")
                                        v_message = variant.get("push_message", "N/A")
                                        v_explanation = variant.get("explanation", "")

                                        # Escape quotes for JavaScript
                                        title_escaped = v_title.replace("'", "\\'").replace('"', "&quot;")
                                        message_escaped = v_message.replace("'", "\\'").replace('"', "&quot;")
                                        explanation_escaped = v_explanation.replace("'", "\\'").replace('"', "&quot;").replace("\n", " ")

                                        # Only show border-bottom if not the last variant
                                        is_last_variant = (v_idx == len(variants))
                                        border_style = "" if is_last_variant else "border-bottom: 1px solid #fff8e1;"

                                        # AI Explanation tooltip with proper hover
                                        tooltip_html = ""
                                        if v_explanation:
                                            tooltip_id = f"tooltip_boost_{segment_type.replace(' ', '_')}_{combo_idx}_{v_idx}"
                                            tooltip_html = f"""
                                            <div style="
                                                display: inline-flex;
                                                align-items: center;
                                                gap: 0.25rem;
                                                position: relative;
                                            ">
                                                <div style="position: relative; display: inline-block;">
                                                    <span
                                                        onmouseenter="document.getElementById('{tooltip_id}').style.display='block'"
                                                        onmouseleave="document.getElementById('{tooltip_id}').style.display='none'"
                                                        style="
                                                            color: #f39c12;
                                                            font-size: 0.75rem;
                                                            cursor: help;
                                                            border: 1px solid #f39c12;
                                                            border-radius: 50%;
                                                            width: 18px;
                                                            height: 18px;
                                                            display: inline-flex;
                                                            align-items: center;
                                                            justify-content: center;
                                                            font-weight: 600;
                                                            background: white;
                                                        ">?</span>
                                                    <div id="{tooltip_id}" style="
                                                        display: none;
                                                        position: absolute;
                                                        bottom: 100%;
                                                        left: 50%;
                                                        transform: translateX(-50%);
                                                        margin-bottom: 8px;
                                                        padding: 0.75rem;
                                                        background: #2c3e50;
                                                        color: white;
                                                        border-radius: 6px;
                                                        font-size: 0.85rem;
                                                        line-height: 1.4;
                                                        white-space: normal;
                                                        width: 300px;
                                                        box-shadow: 0 4px 12px rgba(0,0,0,0.2);
                                                        z-index: 1000;
                                                        text-align: left;
                                                        font-style: normal;
                                                    ">
                                                        <div style="margin-bottom: 0.25rem; font-weight: 600; color: #f39c12;">💡 AI Explanation</div>
                                                        {v_explanation}
                                                        <div style="
                                                            position: absolute;
                                                            top: 100%;
                                                            left: 50%;
                                                            transform: translateX(-50%);
                                                            width: 0;
                                                            height: 0;
                                                            border-left: 8px solid transparent;
                                                            border-right: 8px solid transparent;
                                                            border-top: 8px solid #2c3e50;
                                                        "></div>
                                                    </div>
                                                </div>
                                                <span style="
                                                    color: #888;
                                                    font-size: 0.75rem;
                                                    font-style: italic;
                                                ">Hover for AI Explanation</span>
                                            </div>
                                            """

                                        variants_html += f"""
                                    <div style="
                                        margin-bottom: {'0' if is_last_variant else '1.5rem'};
                                        padding-bottom: {'0' if is_last_variant else '1.5rem'};
                                        {border_style}
                                    ">
                                        <!-- Variant Label -->
                                        <div style="
                                            display: flex;
                                            align-items: center;
                                            justify-content: space-between;
                                            margin-bottom: 0.75rem;
                                        ">
                                            <div style="
                                                color: #e67e22;
                                                font-size: 0.75rem;
                                                text-transform: uppercase;
                                                letter-spacing: 0.5px;
                                                font-weight: 600;
                                            ">Variant {v_idx}</div>
                                            {tooltip_html}
                                        </div>

                                        <!-- Title Row -->
                                        <div style="
                                            display: flex;
                                            align-items: flex-start;
                                            gap: 1rem;
                                            margin-bottom: 0.75rem;
                                        ">
                                            <div style="
                                                color: #888;
                                                font-size: 0.7rem;
                                                text-transform: uppercase;
                                                letter-spacing: 0.5px;
                                                width: 60px;
                                                flex-shrink: 0;
                                                padding-top: 0.5rem;
                                            ">TITLE</div>
                                            <div style="
                                                flex: 1;
                                                color: #2c3e50;
                                                font-size: 0.9rem;
                                                line-height: 1.4;
                                                padding: 0.5rem 0.75rem;
                                                background: #f8f9fa;
                                                border-radius: 4px;
                                                border-left: 3px solid #f39c12;
                                                user-select: all;
                                            ">{v_title}</div>
                                            <button onclick="var btn=this; navigator.clipboard.writeText('{title_escaped}'); btn.innerHTML='✓'; setTimeout(()=>btn.innerHTML='<svg width=\\'14\\' height=\\'14\\' viewBox=\\'0 0 16 16\\' fill=\\'currentColor\\'><path d=\\'M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z\\'/><path d=\\'M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z\\'/></svg>', 1500);" style="
                                                background: transparent;
                                                color: #666;
                                                border: none;
                                                padding: 0.5rem;
                                                cursor: pointer;
                                                transition: color 0.2s;
                                                line-height: 1;
                                                display: flex;
                                                align-items: center;
                                                justify-content: center;
                                                flex-shrink: 0;
                                            " onmouseover="this.style.color='#333'" onmouseout="this.style.color='#666'"><svg width='14' height='14' viewBox='0 0 16 16' fill='currentColor'><path d='M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z'/><path d='M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z'/></svg></button>
                                        </div>

                                        <!-- Message Row -->
                                        <div style="
                                            display: flex;
                                            align-items: flex-start;
                                            gap: 1rem;
                                        ">
                                            <div style="
                                                color: #888;
                                                font-size: 0.7rem;
                                                text-transform: uppercase;
                                                letter-spacing: 0.5px;
                                                width: 60px;
                                                flex-shrink: 0;
                                                padding-top: 0.5rem;
                                            ">MESSAGE</div>
                                            <div style="
                                                flex: 1;
                                                color: #555;
                                                font-size: 0.9rem;
                                                line-height: 1.5;
                                                padding: 0.5rem 0.75rem;
                                                background: #f8f9fa;
                                                border-radius: 4px;
                                                border-left: 3px solid #f39c12;
                                                user-select: all;
                                            ">{v_message}</div>
                                            <button onclick="var btn=this; navigator.clipboard.writeText('{message_escaped}'); btn.innerHTML='✓'; setTimeout(()=>btn.innerHTML='<svg width=\\'14\\' height=\\'14\\' viewBox=\\'0 0 16 16\\' fill=\\'currentColor\\'><path d=\\'M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z\\'/><path d=\\'M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z\\'/></svg>', 1500);" style="
                                                background: transparent;
                                                color: #666;
                                                border: none;
                                                padding: 0.5rem;
                                                cursor: pointer;
                                                transition: color 0.2s;
                                                line-height: 1;
                                                display: flex;
                                                align-items: center;
                                                justify-content: center;
                                                flex-shrink: 0;
                                            " onmouseover="this.style.color='#333'" onmouseout="this.style.color='#666'"><svg width='14' height='14' viewBox='0 0 16 16' fill='currentColor'><path d='M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z'/><path d='M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z'/></svg></button>
                                        </div>
                                    </div>
                                    """
                            else:
                                # No variants - show winning formula summary instead
                                variants_html = f"""
                                <div style="
                                    padding: 1.5rem;
                                    background: linear-gradient(135deg, #fff8e1 0%, #ffe0b2 100%);
                                    border-radius: 6px;
                                    border-left: 4px solid #f39c12;
                                ">
                                    <div style="
                                        color: #e67e22;
                                        font-size: 1rem;
                                        font-weight: 600;
                                        margin-bottom: 1rem;
                                        display: flex;
                                        align-items: center;
                                        gap: 0.5rem;
                                    ">
                                        <span style="font-size: 1.2rem;">🎯</span>
                                        <span>Winning Formula for {segment_type}</span>
                                    </div>
                                    <div style="
                                        color: #555;
                                        font-size: 0.95rem;
                                        line-height: 1.6;
                                        margin-bottom: 1rem;
                                    ">
                                        This combination has shown promise for the <strong>{segment_type}</strong> segment
                                        with <strong>{open_rate_formatted} open rate</strong> and <strong>{sent_formatted} sent</strong> volume.
                                        Use these attributes as a guide when creating content targeted to this segment.
                                    </div>
                                    <div style="
                                        display: grid;
                                        grid-template-columns: repeat(2, 1fr);
                                        gap: 1rem;
                                        padding-top: 1rem;
                                        border-top: 1px solid #ffe082;
                                    ">
                                        <div>
                                            <div style="color: #888; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 0.25rem;">Value Proposition</div>
                                            <div style="color: #e67e22; font-weight: 600;">{value_prop}</div>
                                        </div>
                                        <div>
                                            <div style="color: #888; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 0.25rem;">Tone</div>
                                            <div style="color: #e67e22; font-weight: 600;">{tone}</div>
                                        </div>
                                        <div>
                                            <div style="color: #888; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 0.25rem;">Promo Type</div>
                                            <div style="color: #e67e22; font-weight: 600;">{promo}</div>
                                        </div>
                                    </div>
                                </div>
                                """

                            # Create card layout based on whether variants exist
                            if has_variants:
                                # Left-right split layout when AI content is generated
                                combo_cards_html += f"""
                                <div style="
                                    background: white;
                                    border: 1px solid #e0e0e0;
                                    border-radius: 8px;
                                    padding: 1.25rem;
                                    margin-bottom: 1rem;
                                    display: flex;
                                    gap: 1.5rem;
                                    box-shadow: 0 1px 3px rgba(0,0,0,0.1);
                                ">
                                    <!-- Left: Condensed Attributes (1/3 width) -->
                                    <div style="
                                        min-width: 160px;
                                        max-width: 160px;
                                        padding-right: 1rem;
                                        border-right: 2px solid #fff8e1;
                                    ">
                                        <div style="margin-bottom: 1rem;">
                                            <div style="
                                                color: #888;
                                                font-size: 0.7rem;
                                                text-transform: uppercase;
                                                letter-spacing: 0.5px;
                                                margin-bottom: 0.25rem;
                                            ">Value Proposition</div>
                                            <div style="
                                                color: #e67e22;
                                                font-size: 0.9rem;
                                                font-weight: 600;
                                            ">{value_prop}</div>
                                        </div>

                                        <div style="margin-bottom: 1rem;">
                                            <div style="
                                                color: #888;
                                                font-size: 0.7rem;
                                                text-transform: uppercase;
                                                letter-spacing: 0.5px;
                                                margin-bottom: 0.25rem;
                                            ">Tone</div>
                                            <div style="
                                                color: #e67e22;
                                                font-size: 0.9rem;
                                                font-weight: 600;
                                            ">{tone}</div>
                                        </div>

                                        <div style="margin-bottom: 1rem;">
                                            <div style="
                                                color: #888;
                                                font-size: 0.7rem;
                                                text-transform: uppercase;
                                                letter-spacing: 0.5px;
                                                margin-bottom: 0.25rem;
                                            ">Promo Type</div>
                                            <div style="
                                                color: #e67e22;
                                                font-size: 0.9rem;
                                                font-weight: 600;
                                            ">{promo}</div>
                                        </div>

                                        <div style="margin-bottom: 1rem;">
                                            <div style="
                                                color: #888;
                                                font-size: 0.7rem;
                                                text-transform: uppercase;
                                                letter-spacing: 0.5px;
                                                margin-bottom: 0.25rem;
                                            ">Current Open Rate</div>
                                            <div style="
                                                color: #e67e22;
                                                font-size: 0.9rem;
                                                font-weight: 600;
                                            ">{open_rate_formatted}</div>
                                        </div>

                                        <div>
                                            <div style="
                                                color: #888;
                                                font-size: 0.7rem;
                                                text-transform: uppercase;
                                                letter-spacing: 0.5px;
                                                margin-bottom: 0.25rem;
                                            ">Sent Count</div>
                                            <div style="
                                                color: #e67e22;
                                                font-size: 0.9rem;
                                                font-weight: 600;
                                            ">{sent_formatted}</div>
                                        </div>
                                    </div>

                                    <!-- Right: Suggested Content (2/3 width) -->
                                    <div style="flex: 1; min-width: 0;">
                                        {variants_html}
                                    </div>
                                </div>
                                """

                    # Build segment section with tab data
                    import re as _re
                    slug = _re.sub(r"[^a-z0-9]+", "-", segment_type.lower()).strip("-")
                    table_id = f"boost_table_{segment_type.replace(' ', '_').replace('-', '_')}_{abs(hash(segment_type)) % 10000}"

                    tab_buttons.append(
                        f'<button class="boost-wc-tab{" boost-wc-tab-active" if len(tab_buttons) == 0 else ""}" '
                        f'data-boost-wc-tab="boost-wc-panel-{slug}" '
                        f'onclick="switchBoostWcTab(\'boost-wc-panel-{slug}\')">'
                        f'👤 {segment_type}'
                        f'</button>'
                    )

                    panel_content = f"""
                        <div style="width: 100%; overflow-x: auto;">
                            <style>
                                #{table_id} thead th {{
                                    background: #fff3e0 !important;
                                    color: #2c3e50 !important;
                                    padding: 12px 8px !important;
                                    text-align: center !important;
                                    font-weight: 600 !important;
                                    border-bottom: 2px solid #ddd !important;
                                }}
                                #{table_id} tbody td {{
                                    text-align: center !important;
                                    padding: 12px 8px !important;
                                }}
                            </style>
                            {combo_cards_html.replace('<table style="width: 100%; border-collapse: collapse; background: white;">', f'<table id="{table_id}" class="display" style="width: 100%; border-collapse: collapse; font-size: 13px;">')}
                        </div>
                    """

                    tab_panels.append(
                        f'<div id="boost-wc-panel-{slug}" class="boost-wc-panel{" boost-wc-panel-active" if len(tab_panels) == 0 else ""}">'
                        f'{panel_content}</div>'
                    )

            if not tab_buttons:
                return ""

            boost_top_count_config = BOOST_TOP_N_WINNING_COMBOS_PER_SEGMENT
            boost_top_count_display = max_combos_count if max_combos_count > 0 else (boost_top_count_config or len(tab_buttons))

            tab_js = """
            <script>
            function switchBoostWcTab(panelId) {
                document.querySelectorAll('.boost-wc-tab').forEach(function(btn) {
                    btn.classList.toggle('boost-wc-tab-active', btn.getAttribute('data-boost-wc-tab') === panelId);
                });
                document.querySelectorAll('.boost-wc-panel').forEach(function(p) {
                    var isActive = p.id === panelId;
                    p.classList.toggle('boost-wc-panel-active', isActive);
                    if (isActive && typeof jQuery !== 'undefined' && jQuery.fn.DataTable) {
                        jQuery(p).find('table.display').each(function() {
                            if (jQuery.fn.DataTable.isDataTable(this)) {
                                jQuery(this).DataTable().columns.adjust().draw();
                            } else if (typeof initializeDataTable === 'function') {
                                initializeDataTable(jQuery(this));
                            }
                        });
                    }
                });
            }
            </script>
            """

            tab_css = """
            <style>
            .boost-wc-tab-nav { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 1rem; }
            .boost-wc-tab {
                padding: 0.4rem 1rem; border: 1.5px solid #e0e0e0; border-radius: 999px;
                background: #fff; color: #2c3e50; font-size: 0.875rem; font-weight: 500;
                cursor: pointer; transition: background 0.15s, color 0.15s, border-color 0.15s;
                white-space: nowrap;
            }
            .boost-wc-tab:hover { border-color: #f39c12; color: #f39c12; }
            .boost-wc-tab.boost-wc-tab-active { background: linear-gradient(135deg, #f39c12 0%, #e67e22 100%); border-color: #f39c12; color: #fff; }
            .boost-wc-panel { display: none; }
            .boost-wc-panel.boost-wc-panel-active { display: block; }
            </style>
            """

            return f"""
            {tab_css}
            {tab_js}
            <div style="margin: 1.5rem 0;">
                <div style="
                    background: linear-gradient(135deg, #f39c12 0%, #e67e22 100%);
                    color: white;
                    padding: 1rem 1.25rem;
                    border-radius: 12px 12px 0 0;
                    font-weight: 700;
                    font-size: 1.1rem;
                    display: flex;
                    align-items: center;
                    gap: 0.5rem;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                ">
                    {'🎨 Suggested Content Combinations to Try' if has_variants else '🏆 Winning Combinations'}
                </div>
                <div style="
                    padding: 1.25rem;
                    background: white;
                    border: 2px solid #ffeaa7;
                    border-top: none;
                ">
                    <p style="
                        color: #555;
                        margin: 0 0 1rem 0;
                        padding: 0.75rem;
                        background: #fff8e1;
                        border-radius: 8px;
                        font-size: 0.95rem;
                        line-height: 1.5;
                        border-left: 4px solid #f39c12;
                        width: 100%;
                        box-sizing: border-box;
                    ">
                        🎯 <strong>Why more specific targeting?</strong> Your high-volume content is underperforming when sent broadly to the entire market. By targeting smaller, more specific user segments with tailored messaging, you can improve engagement rates. For each user persona below, we've listed the top 10 best-performing set of recommended labels and provided new content variants for marketers to use directly.
                    </p>
                </div>
                <div style="
                    padding: 1.25rem;
                    background: white;
                    border: 2px solid #ffeaa7;
                    border-top: none;
                    border-radius: 0 0 12px 12px;
                ">
                    <div class="boost-wc-tab-nav">{''.join(tab_buttons)}</div>
                    {''.join(tab_panels)}
                </div>
            </div>
            """

        def render_success_patterns_cards(patterns: list, color_scheme: str = "blue") -> str:
            """
            Render success patterns as visually appealing cards with 2-column layout.

            Args:
                patterns: List of pattern dicts
                color_scheme: "blue" for Amplify or "green" for Continue
            """
            if not patterns:
                return ""

            # Define color schemes
            colors = {
                "blue": {
                    "primary": "#3498db",
                    "secondary": "#2980b9",
                    "light_bg": "#f0f7ff",
                    "border": "#e3f2fd",
                    "bg": "#e3f2fd",
                    "dark": "#1976d2"
                },
                "green": {
                    "primary": "#4caf50",
                    "secondary": "#2e7d32",
                    "light_bg": "#f0f7f0",
                    "border": "#e8f5e9",
                    "bg": "#f0f7f0",
                    "dark": "#2e7d32"
                }
            }

            theme = colors.get(color_scheme, colors["blue"])

            cards_html = ""
            for idx, pattern in enumerate(patterns, 1):
                if isinstance(pattern, dict):
                    name = pattern.get("pattern", "N/A")
                    what_works = pattern.get("what_works", pattern.get("explanation", ""))
                    examples = pattern.get("examples", pattern.get("examples_from_content", []))
                    how_to_replicate = pattern.get("how_to_replicate", pattern.get("how_to_apply", pattern.get("recommendation", "")))

                    # Ensure examples is a list
                    if not isinstance(examples, list):
                        examples = [examples] if examples else []

                    # Build examples HTML
                    examples_html = ""
                    if examples and any(examples):  # Check if list has non-empty items
                        example_items = "".join([
                            f'<li style="margin: 0.5rem 0; color: #555; font-style: italic; line-height: 1.5; font-size: 0.85rem;">"{ex}"</li>'
                            for ex in examples[:3] if ex  # Show max 3, filter empty
                        ])
                        if example_items:
                            examples_html = f"""
                            <div style="
                                background: {theme['light_bg']};
                                border-radius: 8px;
                                padding: 0.75rem;
                                margin-top: 0.75rem;
                            ">
                                <div style="
                                    font-weight: 600;
                                    color: {theme['primary']};
                                    font-size: 0.85rem;
                                    text-transform: uppercase;
                                    letter-spacing: 0.5px;
                                    margin-bottom: 0.5rem;
                                ">
                                    💬 Examples
                                </div>
                                <ul style="margin: 0; padding-left: 1.25rem;">
                                    {example_items}
                                </ul>
                            </div>
                            """

                    # Build "how to replicate" HTML (right column)
                    action_html = ""
                    if how_to_replicate:
                        action_html = f"""
                        <div style="
                            background: {theme['bg']};
                            border-radius: 8px;
                            padding: 0.75rem;
                            height: 100%;
                        ">
                            <div style="
                                font-weight: 600;
                                color: {theme['primary']};
                                font-size: 0.85rem;
                                text-transform: uppercase;
                                letter-spacing: 0.5px;
                                margin-bottom: 0.5rem;
                            ">
                                💡 How to Replicate?
                            </div>
                            <div style="color: {theme['dark']}; line-height: 1.5; font-size: 0.85rem;">
                                {how_to_replicate}
                            </div>
                        </div>
                        """

                    cards_html += f"""
                    <div style="
                        background: linear-gradient(135deg, #ffffff 0%, #f8f9fa 100%);
                        border: 2px solid {theme['border']};
                        border-radius: 12px;
                        padding: 1.5rem;
                        margin-bottom: 1.25rem;
                        box-shadow: 0 2px 8px rgba(0,0,0,0.08);
                    ">
                        <!-- Pattern Title -->
                        <div style="
                            font-weight: 700;
                            font-size: 1.1rem;
                            color: {theme['primary']};
                            margin-bottom: 0.75rem;
                            display: flex;
                            align-items: center;
                            gap: 0.5rem;
                        ">
                            <span style="
                                background: {theme['primary']};
                                color: white;
                                width: 28px;
                                height: 28px;
                                border-radius: 50%;
                                display: inline-flex;
                                align-items: center;
                                justify-content: center;
                                font-size: 0.85rem;
                                font-weight: 600;
                            ">{idx}</span>
                            {name}
                        </div>

                        <!-- 2-Column Layout: Left (What Works + Examples) | Right (How to Replicate) -->
                        <div style="display: flex; gap: 1rem; align-items: stretch;">
                            <!-- Left Column (2/3 width) -->
                            <div style="flex: 2; display: flex; flex-direction: column;">
                                <!-- What Works Section -->
                                <div style="
                                    background: white;
                                    border-radius: 8px;
                                    padding: 0.75rem;
                                    border-left: 3px solid {theme['primary']};
                                ">
                                    <div style="
                                        font-weight: 600;
                                        color: {theme['primary']};
                                        font-size: 0.85rem;
                                        text-transform: uppercase;
                                        letter-spacing: 0.5px;
                                        margin-bottom: 0.5rem;
                                    ">
                                        ✓ What Works?
                                    </div>
                                    <div style="color: #555; line-height: 1.6; font-size: 0.85rem;">
                                        {what_works}
                                    </div>
                                </div>

                                <!-- Examples Section -->
                                {examples_html}
                            </div>

                            <!-- Right Column (1/3 width) -->
                            <div style="flex: 1;">
                                {action_html}
                            </div>
                        </div>
                    </div>
                    """

            return f"""
            <div style="margin: 1.5rem 0;">
                <div style="
                    background: linear-gradient(135deg, {theme['primary']} 0%, {theme['secondary']} 100%);
                    color: white;
                    padding: 1rem 1.25rem;
                    border-radius: 12px 12px 0 0;
                    font-weight: 700;
                    font-size: 1.1rem;
                    display: flex;
                    align-items: center;
                    gap: 0.5rem;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                ">
                    ✨ Success Patterns - What Works & How to Replicate
                </div>
                <div style="
                    padding: 1.25rem;
                    background: white;
                    border: 2px solid {theme['border']};
                    border-top: none;
                    border-radius: 0 0 12px 12px;
                ">
                    <p style="
                        color: #555;
                        margin: 0 0 1.25rem 0;
                        padding: 0.75rem;
                        background: {theme['bg']};
                        border-radius: 8px;
                        font-size: 0.95rem;
                        line-height: 1.5;
                        border-left: 4px solid {theme['primary']};
                    ">
                        🎯 These are strategies derived from push marketing content that have shown high potential. Apply them in future campaigns to replicate the success.
                    </p>
                    {cards_html}
                </div>
            </div>
            """

        def render_anti_patterns_cards(patterns: list) -> str:
            """
            Render common pitfalls as visually appealing cards with 2-column layout (RED theme).
            Similar to success patterns but inverted for warnings.

            Args:
                patterns: List of pitfall dicts with keys:
                    - pattern: Pattern name
                    - why_it_doesnt_work: Explanation of why this doesn't work
                    - how_to_avoid: Guidance on what to do instead
                    - examples: List of example words/phrases
            """
            if not patterns:
                return ""

            # Red/warning color scheme
            theme = {
                "primary": "#e74c3c",
                "secondary": "#c0392b",
                "light_bg": "#fff5f5",
                "border": "#ffebee",
                "bg": "#ffebee",
                "dark": "#c0392b"
            }

            cards_html = ""
            for idx, pattern in enumerate(patterns, 1):
                if isinstance(pattern, dict):
                    name = pattern.get("pattern", "N/A")
                    why_doesnt_work = pattern.get("why_it_doesnt_work", "")
                    examples = pattern.get("examples", [])
                    how_to_avoid = pattern.get("how_to_avoid", "")

                    # Ensure examples is a list
                    if not isinstance(examples, list):
                        examples = [examples] if examples else []

                    # Build examples HTML
                    examples_html = ""
                    if examples and any(examples):  # Check if list has non-empty items
                        example_items = "".join([
                            f'<li style="margin: 0.5rem 0; color: #555; font-style: italic; line-height: 1.6; font-size: 0.85rem; word-wrap: break-word; white-space: normal;">"{ex}"</li>'
                            for ex in examples[:5] if ex  # Show max 5 examples
                        ])
                        if example_items:
                            examples_html = f"""
                            <div style="
                                background: {theme['light_bg']};
                                border-radius: 8px;
                                padding: 0.75rem;
                                margin-top: 0.75rem;
                            ">
                                <div style="
                                    font-weight: 600;
                                    color: {theme['primary']};
                                    font-size: 0.85rem;
                                    text-transform: uppercase;
                                    letter-spacing: 0.5px;
                                    margin-bottom: 0.5rem;
                                ">
                                    ⚠️ Examples from Low-Performing Content
                                </div>
                                <ul style="margin: 0; padding-left: 1.25rem;">
                                    {example_items}
                                </ul>
                            </div>
                            """

                    # Build "how to avoid" HTML (right column)
                    action_html = ""
                    if how_to_avoid:
                        action_html = f"""
                        <div style="
                            background: {theme['bg']};
                            border-radius: 8px;
                            padding: 0.75rem;
                            height: 100%;
                        ">
                            <div style="
                                font-weight: 600;
                                color: {theme['primary']};
                                font-size: 0.85rem;
                                text-transform: uppercase;
                                letter-spacing: 0.5px;
                                margin-bottom: 0.5rem;
                            ">
                                🛡️ How to Avoid?
                            </div>
                            <div style="color: {theme['dark']}; line-height: 1.5; font-size: 0.85rem;">
                                {how_to_avoid}
                            </div>
                        </div>
                        """

                    cards_html += f"""
                    <div style="
                        background: linear-gradient(135deg, #ffffff 0%, #f8f9fa 100%);
                        border: 2px solid {theme['border']};
                        border-radius: 12px;
                        padding: 1.5rem;
                        margin-bottom: 1.25rem;
                        box-shadow: 0 2px 8px rgba(0,0,0,0.08);
                    ">
                        <!-- Pattern Title -->
                        <div style="
                            font-weight: 700;
                            font-size: 1.1rem;
                            color: {theme['primary']};
                            margin-bottom: 0.75rem;
                            display: flex;
                            align-items: center;
                            gap: 0.5rem;
                        ">
                            <span style="
                                background: {theme['primary']};
                                color: white;
                                width: 28px;
                                height: 28px;
                                border-radius: 50%;
                                display: inline-flex;
                                align-items: center;
                                justify-content: center;
                                font-size: 0.85rem;
                                font-weight: 600;
                            ">{idx}</span>
                            {name}
                        </div>

                        <!-- 2-Column Layout: Left (Why It Doesn't Work + Examples) | Right (How to Avoid) -->
                        <div style="display: flex; gap: 1rem; align-items: stretch;">
                            <!-- Left Column (2/3 width) -->
                            <div style="flex: 2; display: flex; flex-direction: column;">
                                <!-- Why It Doesn't Work Section -->
                                <div style="
                                    background: white;
                                    border-radius: 8px;
                                    padding: 0.75rem;
                                    border-left: 3px solid {theme['primary']};
                                ">
                                    <div style="
                                        font-weight: 600;
                                        color: {theme['primary']};
                                        font-size: 0.85rem;
                                        text-transform: uppercase;
                                        letter-spacing: 0.5px;
                                        margin-bottom: 0.5rem;
                                    ">
                                        ✗ Why It Doesn't Work?
                                    </div>
                                    <div style="color: #555; line-height: 1.6; font-size: 0.85rem;">
                                        {why_doesnt_work}
                                    </div>
                                </div>

                                <!-- Examples Section -->
                                {examples_html}
                            </div>

                            <!-- Right Column (1/3 width) -->
                            <div style="flex: 1;">
                                {action_html}
                            </div>
                        </div>
                    </div>
                    """

            return f"""
            <div style="margin: 1.5rem 0;">
                <div style="
                    background: linear-gradient(135deg, {theme['primary']} 0%, {theme['secondary']} 100%);
                    color: white;
                    padding: 1rem 1.25rem;
                    border-radius: 12px 12px 0 0;
                    font-weight: 700;
                    font-size: 1.1rem;
                    display: flex;
                    align-items: center;
                    gap: 0.5rem;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                ">
                    ⚠️ Common Pitfalls - What to Avoid & How
                </div>
                <div style="
                    padding: 1.25rem;
                    background: white;
                    border: 2px solid {theme['border']};
                    border-top: none;
                    border-radius: 0 0 12px 12px;
                ">
                    <p style="
                        color: #555;
                        margin: 0 0 1.25rem 0;
                        padding: 0.75rem;
                        background: {theme['bg']};
                        border-radius: 8px;
                        font-size: 0.95rem;
                        line-height: 1.5;
                        border-left: 4px solid {theme['primary']};
                    ">
                        🚫 These are the most common pitfalls identified in low-performing content. Avoid these patterns to improve engagement and open rates.
                    </p>
                    {cards_html}
                </div>
            </div>
            """

        def render_segment_recommendations(recommendations: list, header_style: str, quadrant_type: str) -> str:
            """Render segment-specific recommendations as a table."""
            if not recommendations:
                return ""

            rows = ""
            for rec in recommendations:
                if isinstance(rec, dict):
                    segment = rec.get("segment", "N/A")

                    # Handle different field names based on quadrant type
                    if quadrant_type in ["Continue", "Amplify"]:
                        combo = rec.get("winning_combo", "N/A")
                        action = rec.get("recommendation", "")
                        combo_label = "Winning Combo"
                        # Use blue for Amplify, green for Continue
                        combo_style = "color: #3498db; font-weight: 600;" if quadrant_type == "Amplify" else "color: #27ae60; font-weight: 600;"
                    else:  # Boost, Deprioritise
                        combo = rec.get("failing_combo", "N/A")
                        action = rec.get("recommendation", rec.get("lesson", ""))
                        combo_label = "Issue"
                        combo_style = "color: #e74c3c; font-weight: 600;"

                    action_html = f'<div style="color: #555; font-size: 0.85em; margin-top: 0.25rem;">{action}</div>' if action else ""

                    rows += f"""
                    <tr>
                        <td style="{td_style} font-weight: 600; width: 18%; color: #333;">👤 {segment}</td>
                        <td style="{td_style}; {combo_style} width: 32%;">{combo}</td>
                        <td style="{td_style} color: #555; width: 50%;">{action_html}</td>
                    </tr>
                    """

            if not rows:
                return ""

            icon = "🎯" if quadrant_type in ["Continue", "Amplify"] else "⚠️"
            title = "Segment-Specific Recommendations" if quadrant_type in ["Continue", "Amplify"] else "Segment-Specific Issues"

            return f"""
            <div style="margin-bottom: 1.25rem;">
                <table style="{table_style}">
                    <thead>
                        <tr>
                            <th colspan="3" style="{header_style}">{icon} {title}</th>
                        </tr>
                        <tr style="background: #f8f9fa;">
                            <th style="padding: 0.5rem 0.75rem; text-align: left; font-weight: 600; font-size: 0.8rem; color: #666; width: 18%;">User Segment</th>
                            <th style="padding: 0.5rem 0.75rem; text-align: left; font-weight: 600; font-size: 0.8rem; color: #666; width: 32%;">{combo_label}</th>
                            <th style="padding: 0.5rem 0.75rem; text-align: left; font-weight: 600; font-size: 0.8rem; color: #666; width: 50%;">Recommendation</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows}
                    </tbody>
                </table>
            </div>
            """

        def render_callout(text: str, icon: str, bg_color: str, border_color: str, text_color: str) -> str:
            """Render a callout box."""
            if not text:
                return ""
            return f"""
            <div style="margin-bottom: 1rem; padding: 0.75rem 1rem; background: {bg_color}; border-left: 4px solid {border_color}; border-radius: 4px;">
                <span style="font-weight: 600; color: {text_color};">{icon}</span>
                <span style="color: #555;"> {text}</span>
            </div>
            """

        html = ""

        # Render based on quadrant type
        if quadrant_name in ["Continue", "Amplify"]:
            # Success Patterns (NEW structure)
            success_patterns = insights.get("success_patterns", [])
            # Fallback to old structure if new one not present
            if not success_patterns:
                success_patterns = insights.get("success_factors", [])

            # Use card-based rendering for both Continue and Amplify (modern design)
            if quadrant_name in ["Continue", "Amplify"] and success_patterns:
                color_scheme = "green" if quadrant_name == "Continue" else "blue"
                html += render_success_patterns_cards(success_patterns, color_scheme=color_scheme)

            # Winning Elements table (NEW structure)
            winning_elements = insights.get("winning_elements", {})
            if winning_elements:
                html += render_elements_table(winning_elements, th_style_success, "🎯 Winning Elements", is_success=True)
            else:
                # Fallback to old winning_combinations structure
                winning_combos = insights.get("winning_combinations", [])
                if winning_combos:
                    # Convert old format to elements format for display
                    pass  # Skip for now, patterns table is sufficient

            # Segment-specific recommendations (NEW)
            segment_recommendations = insights.get("segment_recommendations", [])
            if segment_recommendations:
                html += render_segment_recommendations(segment_recommendations, th_style_success, quadrant_name)

            # Amplify-specific sections
            if quadrant_name == "Amplify":
                scale_opportunity = insights.get("scale_opportunity", "")
                html += render_callout(scale_opportunity, "🚀 Scale Opportunity:", "#e8f5e9", "#4caf50", "#2e7d32")

                # Scale-Up Opportunities Section (NEW - show actual high-performing content to scale)
                scale_up_opportunities = insights.get("scale_up_opportunities", [])
                if scale_up_opportunities:
                    html += render_scale_up_opportunities(scale_up_opportunities, th_style_success)

            # Show note if insufficient content for analysis (for both Continue and Amplify)
            note = insights.get("note", "")
            if note:
                html += f"""
                <div style="
                    background: #fff9e6;
                    border: 2px solid #ffd966;
                    border-radius: 8px;
                    padding: 1rem;
                    margin: 1rem 0;
                    color: #856404;
                    font-size: 0.9rem;
                    line-height: 1.5;
                ">
                    ℹ️ <strong>Note:</strong> {note}
                </div>
                """

        elif quadrant_name == "Boost":
            # Suggested Combinations (NEW - content variants by segment)
            suggested_combinations = insights.get("suggested_combinations", [])
            if suggested_combinations:
                html += render_suggested_combinations(suggested_combinations)

            # Problems Identified table (OLD structure - fallback)
            problems = insights.get("problems_identified", [])
            # Fallback to old structure
            if not problems:
                problems = insights.get("what_needs_improvement", [])
            if problems:
                html += render_patterns_table(problems, th_style_warning, "Problems Identified", "⚠️", show_recommendation=True)

            # Failing Elements table (OLD structure - fallback)
            failing_elements = insights.get("failing_elements", {})
            if failing_elements:
                html += render_elements_table(failing_elements, th_style_warning, "⚠️ Failing Elements", is_success=False)

            # Segment-specific issues (OLD structure - fallback)
            segment_recommendations = insights.get("segment_recommendations", [])
            if segment_recommendations:
                html += render_segment_recommendations(segment_recommendations, th_style_warning, quadrant_name)

            # Rewrite Suggestions table (OLD structure - fallback)
            rewrite_suggestions = insights.get("rewrite_suggestions", [])
            if rewrite_suggestions:
                html += render_rewrite_suggestions(rewrite_suggestions, th_style_info)

            # Show note if insufficient content for analysis
            note = insights.get("note", "")
            if note:
                html += f"""
                <div style="
                    background: #fff9e6;
                    border: 2px solid #ffd966;
                    border-radius: 8px;
                    padding: 1rem;
                    margin: 1rem 0;
                    color: #856404;
                    font-size: 0.9rem;
                    line-height: 1.5;
                ">
                    ℹ️ <strong>Note:</strong> {note}
                </div>
                """

        elif quadrant_name == "Deprioritise":
            # Anti-Patterns cards (NEW structure - beautiful card design)
            anti_patterns = insights.get("anti_patterns", [])
            # Fallback to old structure
            if not anti_patterns:
                anti_patterns = insights.get("why_it_underperforms", [])
            if anti_patterns:
                html += render_anti_patterns_cards(anti_patterns)

            # Show note if insufficient content for analysis
            note = insights.get("note", "")
            if note:
                html += f"""
                <div style="
                    background: #fff9e6;
                    border: 2px solid #ffd966;
                    border-radius: 8px;
                    padding: 1rem;
                    margin: 1rem 0;
                    color: #856404;
                    font-size: 0.9rem;
                    line-height: 1.5;
                ">
                    ⚠️ <strong>Note:</strong> {note}
                </div>
                """

            # Failing Elements table (NEW structure)
            failing_elements = insights.get("failing_elements", {})
            if failing_elements:
                html += render_elements_table(failing_elements, th_style_danger, "🚫 Failing Elements", is_success=False)

            # Segment-specific issues (NEW)
            segment_recommendations = insights.get("segment_recommendations", [])
            if segment_recommendations:
                html += render_segment_recommendations(segment_recommendations, th_style_danger, quadrant_name)

            # Key Lessons (NEW structure - array)
            key_lessons = insights.get("key_lessons", [])
            if key_lessons:
                html += render_key_lessons(key_lessons, th_style_danger)
            else:
                # Fallback to old lessons_learned (string)
                lessons_learned = insights.get("lessons_learned", "")
                if lessons_learned:
                    html += render_callout(lessons_learned, "📝 Lesson Learned:", "#fce4ec", "#e91e63", "#c2185b")

        return html or '<p style="color: #666; font-style: italic;">No insights available for this quadrant.</p>'

    def _generate_scs_list_items(self, items: list) -> str:
        """Generate HTML list items for Start/Continue/Stop sections."""
        if not items or len(items) == 0:
            return "<li>No recommendations available.</li>"

        html_items = []
        for item in items:
            if isinstance(item, str):
                html_items.append(f"<li>{item}</li>")
            elif isinstance(item, dict) and "text" in item:
                html_items.append(f"<li>{item['text']}</li>")

        return "\n            ".join(html_items) if html_items else "<li>No recommendations available.</li>"

    def _generate_recommendations_section(self, quadrant_data: dict) -> str:
        """
        Generate HTML for recommendations section.
        Handles both:
        1. NEW format: recommendations as a list of strings (from new quadrant agents)
        2. OLD format: recommendations as a dict with tone_cvp_pairs, segments, etc.
        """
        recommendations = quadrant_data.get("recommendations", {})

        if not recommendations:
            return ""

        # NEW FORMAT: If recommendations is a list (from new quadrant agents), render as bullet list
        if isinstance(recommendations, list):
            items_html = "".join([f'<li style="margin-bottom: 0.75rem; color: #555;">{rec}</li>' for rec in recommendations])
            return f"""
            <div style="margin-top: 1rem; padding: 1rem; background: #e8f5e9; border-radius: 8px; border-left: 4px solid #4caf50;">
                <div style="font-weight: 600; color: #2e7d32; margin-bottom: 0.75rem; font-size: 1.05rem;">💡 Recommendations:</div>
                <ul style="margin: 0; padding-left: 1.5rem;">
                    {items_html}
                </ul>
            </div>
            """

        # OLD/LEGACY format support (dict with structured fields)
        if not isinstance(recommendations, dict):
            return ""

        tone_cvp_pairs = recommendations.get("tone_cvp_pairs", [])
        segments = recommendations.get("segments", [])
        timing = recommendations.get("timing", "N/A")
        reasoning = recommendations.get("reasoning", "")
        keywords = recommendations.get("keywords", [])

        if not tone_cvp_pairs and not segments and not keywords:
            return ""

        tone_cvp_html = "".join([f"<li>{pair}</li>" for pair in tone_cvp_pairs]) if tone_cvp_pairs else "<li>N/A</li>"
        segments_html = "".join([f"<li>{seg}</li>" for seg in segments]) if segments else "<li>N/A</li>"
        keywords_html = "".join([f"<li>{kw}</li>" for kw in keywords]) if keywords else "<li>N/A</li>"

        return f"""
        <p><strong>Tone | CVPs:</strong></p>
        <ul>{tone_cvp_html}</ul>

        <p><strong>Segment:</strong></p>
        <ul>{segments_html}</ul>

        <p><strong>Time:</strong></p>
        <p>{timing}</p>

        <p><strong>Reasoning:</strong></p>
        <p>{reasoning}</p>

        <p><strong>Keywords:</strong></p>
        <ul>{keywords_html}</ul>
        """

    def _generate_winning_formulas_table(self, quadrant_data: dict) -> str:
        """
        Generate HTML for winning formulas with AI-generated content variants.
        - When GENERATE_AI_CONTENT=True: Shows left-right split (attributes 1/3, content 2/3)
        - When GENERATE_AI_CONTENT=False: Shows full-width grid layout (left to right, multiple rows)
        """
        winning_formulas = quadrant_data.get("winning_formulas", [])

        if not winning_formulas:
            return ""

        # Check if any formulas have variants (AI content generated)
        has_variants = any(formula.get("variants", []) for formula in winning_formulas)

        # Sort by open rate (descending) and limit to CONTINUE_TOP_N_WINNING_COMBOS when no variants
        if not has_variants:
            winning_formulas = sorted(winning_formulas, key=lambda x: x.get("open_rate", 0), reverse=True)[:CONTINUE_TOP_N_WINNING_COMBOS]

        # Build table structure when no variants, or individual cards when variants exist
        if not has_variants:
            # Table layout: header + rows
            table_rows = []
            for idx, formula in enumerate(winning_formulas, 1):
                value_prop = formula.get("value_proposition", "N/A")
                tone = formula.get("primary_tone", "N/A")
                promo = formula.get("promo_type", "N/A")
                open_rate = formula.get("open_rate", 0)
                open_rate_display = f"{open_rate:.3%}" if isinstance(open_rate, (int, float)) else "N/A"
                sent_count = formula.get("sent_count", 0)
                sent_formatted = f"{int(sent_count):,}" if sent_count else "N/A"

                table_rows.append(f"""
                <tr>
                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{value_prop}</td>
                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{tone}</td>
                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{promo}</td>
                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{sent_formatted}</td>
                    <td style="padding: 12px 8px; color: #2c3e50; font-size: 13px; text-align: center;">{open_rate_display}</td>
                </tr>
                """)

            table_id = f"continue_table_{abs(hash(str(winning_formulas))) % 10000}"
            cards_html = [f"""
            <div style="width: 100%; overflow-x: auto;">
                <style>
                    #{table_id} thead th {{
                        background: #e8f5e9 !important;
                        color: #2c3e50 !important;
                        padding: 12px 8px !important;
                        text-align: center !important;
                        font-weight: 600 !important;
                        border-bottom: 2px solid #ddd !important;
                    }}
                    #{table_id} thead th:nth-child(4),
                    #{table_id} thead th:nth-child(5) {{
                        text-align: center !important;
                    }}
                    #{table_id} tbody td {{
                        text-align: center !important;
                        padding: 12px 8px !important;
                    }}
                    #{table_id} tbody td:nth-child(4),
                    #{table_id} tbody td:nth-child(5) {{
                        text-align: center !important;
                    }}
                </style>
                <table id="{table_id}" class="display" style="width: 100%; border-collapse: collapse; font-size: 13px;">
                    <thead>
                        <tr>
                            <th style="width: 22%; text-align: center;">Value Proposition</th>
                            <th style="width: 15%; text-align: center;">Tone</th>
                            <th style="width: 18%; text-align: center;">Promo Type</th>
                            <th style="width: 22.5%; text-align: center;">Sent Volume</th>
                            <th style="width: 22.5%; text-align: center;">Open Rate</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(table_rows)}
                    </tbody>
                </table>
            </div>
            """]
        else:
            # Original card layout when variants exist
            cards_html = []
            for idx, formula in enumerate(winning_formulas, 1):
                value_prop = formula.get("value_proposition", "N/A")
                tone = formula.get("primary_tone", "N/A")
                promo = formula.get("promo_type", "N/A")
                open_rate = formula.get("open_rate", 0)
                open_rate_display = f"{open_rate:.3%}" if isinstance(open_rate, (int, float)) else "N/A"
                variants = formula.get("variants", [])
                sent_count = formula.get("sent_count", 0)
                sent_formatted = f"{int(sent_count):,}" if sent_count else "N/A"

                # Build variants HTML (3 variants in vertical stack) OR winning formula summary
                variants_html = ""
                if variants:
                    # AI-generated content variants exist
                    for v_idx, variant in enumerate(variants, 1):
                        title = variant.get("push_title", "")
                        message = variant.get("push_message", "")

                        # Escape quotes for JavaScript
                        title_escaped = title.replace("'", "\\'").replace('"', "&quot;")
                        message_escaped = message.replace("'", "\\'").replace('"', "&quot;")

                        # Only show border-bottom if not the last variant
                        is_last_variant = (v_idx == len(variants))
                        border_style = "" if is_last_variant else "border-bottom: 1px solid #e8f5e9;"

                        variants_html += f"""
                        <div style="
                            margin-bottom: {'0' if is_last_variant else '1.5rem'};
                            padding-bottom: {'0' if is_last_variant else '1.5rem'};
                            {border_style}
                        ">
                            <!-- Variant Label -->
                            <div style="
                                color: #2e7d32;
                                font-size: 0.75rem;
                                text-transform: uppercase;
                                letter-spacing: 0.5px;
                                font-weight: 600;
                                margin-bottom: 0.75rem;
                            ">Variant {v_idx}</div>

                    <!-- Title Row -->
                    <div style="
                        display: flex;
                        align-items: flex-start;
                        gap: 1rem;
                        margin-bottom: 0.75rem;
                    ">
                        <div style="
                            color: #888;
                            font-size: 0.7rem;
                            text-transform: uppercase;
                            letter-spacing: 0.5px;
                            width: 60px;
                            flex-shrink: 0;
                            padding-top: 0.5rem;
                        ">TITLE</div>
                        <div style="
                            flex: 1;
                            color: #2c3e50;
                            font-size: 0.9rem;
                            line-height: 1.4;
                            padding: 0.5rem 0.75rem;
                            background: #f8f9fa;
                            border-radius: 4px;
                            border-left: 3px solid #4caf50;
                            user-select: all;
                        ">{title}</div>
                        <button onclick="var btn=this; navigator.clipboard.writeText('{title_escaped}'); btn.innerHTML='✓'; setTimeout(()=>btn.innerHTML='<svg width=\\'14\\' height=\\'14\\' viewBox=\\'0 0 16 16\\' fill=\\'currentColor\\'><path d=\\'M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z\\'/><path d=\\'M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z\\'/></svg>', 1500);" style="
                            background: transparent;
                            color: #666;
                            border: none;
                            padding: 0.5rem;
                            cursor: pointer;
                            transition: color 0.2s;
                            line-height: 1;
                            display: flex;
                            align-items: center;
                            justify-content: center;
                            flex-shrink: 0;
                        " onmouseover="this.style.color='#333'" onmouseout="this.style.color='#666'"><svg width='14' height='14' viewBox='0 0 16 16' fill='currentColor'><path d='M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z'/><path d='M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z'/></svg></button>
                    </div>

                    <!-- Message Row -->
                    <div style="
                        display: flex;
                        align-items: flex-start;
                        gap: 1rem;
                    ">
                        <div style="
                            color: #888;
                            font-size: 0.7rem;
                            text-transform: uppercase;
                            letter-spacing: 0.5px;
                            width: 60px;
                            flex-shrink: 0;
                            padding-top: 0.5rem;
                        ">MESSAGE</div>
                        <div style="
                            flex: 1;
                            color: #555;
                            font-size: 0.9rem;
                            line-height: 1.5;
                            padding: 0.5rem 0.75rem;
                            background: #f8f9fa;
                            border-radius: 4px;
                            border-left: 3px solid #4caf50;
                            user-select: all;
                        ">{message}</div>
                        <button onclick="var btn=this; navigator.clipboard.writeText('{message_escaped}'); btn.innerHTML='✓'; setTimeout(()=>btn.innerHTML='<svg width=\\'14\\' height=\\'14\\' viewBox=\\'0 0 16 16\\' fill=\\'currentColor\\'><path d=\\'M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z\\'/><path d=\\'M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z\\'/></svg>', 1500);" style="
                            background: transparent;
                            color: #666;
                            border: none;
                            padding: 0.5rem;
                            cursor: pointer;
                            transition: color 0.2s;
                            line-height: 1;
                            display: flex;
                            align-items: center;
                            justify-content: center;
                            flex-shrink: 0;
                        " onmouseover="this.style.color='#333'" onmouseout="this.style.color='#666'"><svg width='14' height='14' viewBox='0 0 16 16' fill='currentColor'><path d='M4 1.5H3a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3.5a2 2 0 0 0-2-2h-1v1h1a1 1 0 0 1 1 1V14a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V3.5a1 1 0 0 1 1-1h1v-1z'/><path d='M9.5 1a.5.5 0 0 1 .5.5v1a.5.5 0 0 1-.5.5h-3a.5.5 0 0 1-.5-.5v-1a.5.5 0 0 1 .5-.5h3zm-3-1A1.5 1.5 0 0 0 5 1.5v1A1.5 1.5 0 0 0 6.5 4h3A1.5 1.5 0 0 0 11 2.5v-1A1.5 1.5 0 0 0 9.5 0h-3z'/></svg></button>
                            </div>
                        </div>
                        """
                else:
                    # No variants - show winning formula summary instead
                    variants_html = f"""
                <div style="
                    padding: 1.5rem;
                    background: linear-gradient(135deg, #f1f8e9 0%, #e8f5e9 100%);
                    border-radius: 6px;
                    border-left: 4px solid #4caf50;
                ">
                    <div style="
                        color: #2e7d32;
                        font-size: 1rem;
                        font-weight: 600;
                        margin-bottom: 1rem;
                        display: flex;
                        align-items: center;
                        gap: 0.5rem;
                    ">
                        <span style="font-size: 1.2rem;">🏆</span>
                        <span>Winning Formula</span>
                    </div>
                    <div style="
                        color: #555;
                        font-size: 0.95rem;
                        line-height: 1.6;
                        margin-bottom: 1rem;
                    ">
                        This combination has proven successful with <strong>{open_rate_display} open rate</strong>
                        and <strong>{sent_formatted} sent</strong> volume. Use these attributes as a guide when creating new content.
                    </div>
                    <div style="
                        display: grid;
                        grid-template-columns: repeat(2, 1fr);
                        gap: 1rem;
                        padding-top: 1rem;
                        border-top: 1px solid #c8e6c9;
                    ">
                        <div>
                            <div style="color: #888; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 0.25rem;">Value Proposition</div>
                            <div style="color: #2e7d32; font-weight: 600;">{value_prop}</div>
                        </div>
                        <div>
                            <div style="color: #888; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 0.25rem;">Tone</div>
                            <div style="color: #2e7d32; font-weight: 600;">{tone}</div>
                        </div>
                        <div>
                            <div style="color: #888; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 0.25rem;">Promo Type</div>
                            <div style="color: #2e7d32; font-weight: 600;">{promo}</div>
                        </div>
                    </div>
                </div>
                """

                # Create card layout based on whether variants exist
                if has_variants:
                    # Left-right split layout when AI content is generated
                    cards_html.append(f"""
                    <div style="
                        background: white;
                        border: 1px solid #e0e0e0;
                        border-radius: 8px;
                        padding: 1.25rem;
                        margin-bottom: 1rem;
                        display: flex;
                        gap: 1.5rem;
                        box-shadow: 0 1px 3px rgba(0,0,0,0.1);
                    ">
                        <!-- Left: Condensed Attributes (1/3 width) -->
                        <div style="
                            min-width: 160px;
                            max-width: 160px;
                            padding-right: 1rem;
                            border-right: 2px solid #e8f5e9;
                        ">
                            <div style="margin-bottom: 1rem;">
                                <div style="
                                    color: #888;
                                    font-size: 0.7rem;
                                    text-transform: uppercase;
                                    letter-spacing: 0.5px;
                                    margin-bottom: 0.25rem;
                                ">Value Proposition</div>
                                <div style="
                                    color: #2e7d32;
                                    font-size: 0.9rem;
                                    font-weight: 600;
                                ">{value_prop}</div>
                            </div>

                            <div style="margin-bottom: 1rem;">
                                <div style="
                                    color: #888;
                                    font-size: 0.7rem;
                                    text-transform: uppercase;
                                    letter-spacing: 0.5px;
                                    margin-bottom: 0.25rem;
                                ">Tone</div>
                                <div style="
                                    color: #2e7d32;
                                    font-size: 0.9rem;
                                    font-weight: 600;
                                ">{tone}</div>
                            </div>

                            <div style="margin-bottom: 1rem;">
                                <div style="
                                    color: #888;
                                    font-size: 0.7rem;
                                    text-transform: uppercase;
                                    letter-spacing: 0.5px;
                                    margin-bottom: 0.25rem;
                                ">Promo Type</div>
                                <div style="
                                    color: #2e7d32;
                                    font-size: 0.9rem;
                                    font-weight: 600;
                                ">{promo}</div>
                            </div>

                            <div>
                                <div style="
                                    color: #888;
                                    font-size: 0.7rem;
                                    text-transform: uppercase;
                                    letter-spacing: 0.5px;
                                    margin-bottom: 0.25rem;
                                ">Open Rate</div>
                                <div style="
                                    color: #2e7d32;
                                    font-size: 0.9rem;
                                    font-weight: 600;
                                ">{open_rate_display}</div>
                            </div>
                        </div>

                        <!-- Right: Suggested Content (2/3 width) -->
                        <div style="flex: 1; min-width: 0;">
                            {variants_html}
                        </div>
                    </div>
                    """)

        # Determine header text based on whether AI content was generated
        header_text = "🏆 Winning Combinations - AI-Generated Content" if has_variants else "🏆 Winning Combinations"

        continue_top_count_config = CONTINUE_TOP_N_WINNING_COMBOS
        continue_top_count_actual = len(winning_formulas) if continue_top_count_config is None else min(len(winning_formulas), continue_top_count_config)

        output_html = f"""
        <div style="margin-top: 2rem; margin-bottom: 2rem;">
            <div style="
                background: linear-gradient(135deg, #4caf50 0%, #2e7d32 100%);
                color: white;
                padding: 1rem 1.25rem;
                border-radius: 12px 12px 0 0;
                font-weight: 700;
                font-size: 1.1rem;
                display: flex;
                align-items: center;
                gap: 0.5rem;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            ">
                {header_text}
            </div>
            <div style="
                padding: 1.25rem;
                background: white;
                border: 2px solid #e8f5e9;
                border-top: none;
            ">
                <p style="
                    color: #555;
                    margin: 0 0 1rem 0;
                    padding: 0.75rem;
                    background: #f0f7f0;
                    border-radius: 8px;
                    font-size: 0.95rem;
                    line-height: 1.5;
                    border-left: 4px solid #4caf50;
                ">
                    🎯 These are winning combinations based on your best-performing content. Below are the top 10 best-performing set of recommended labels. Apply them in future campaigns to replicate the success.
                </p>
            </div>
            <div style="
                background: white;
                border: 1px solid #e0e0e0;
                border-top: none;
                border-radius: 0 0 12px 12px;
                padding: 1.5rem;
                box-shadow: 0 2px 8px rgba(0,0,0,0.05);
            ">
                {''.join(cards_html)}
            </div>
        </div>
        """

        return output_html

    def _generate_start_continue_stop_insights(
        self,
        open_rate_data: dict,
        stc_data: dict,
        content_variety_data: dict,
        continue_count: int,
        amplify_count: int,
        boost_count: int,
        deprioritise_count: int
    ) -> dict:
        """
        Generate Start/Continue/Stop insights using LLM.
        Returns a structured dict with 'start', 'continue', 'stop' keys.
        """
        # Prepare context for LLM
        open_rate_current = open_rate_data.get("current_value", "N/A")
        open_rate_mom = open_rate_data.get("mom_trend", "N/A")
        stc_current = stc_data.get("current_value", "N/A")
        stc_mom = stc_data.get("mom_trend", "N/A")

        context = f"""
You are analyzing communications performance data for {self.country} in the {self.vertical} vertical.

**Current Performance:**
- Open Rate: {open_rate_current} (MoM: {open_rate_mom})
- Session Traffic Contribution (STC): {stc_current} (MoM: {stc_mom})

**Content Analysis:**
- Continue quadrant (high reach + high engagement): {continue_count} templates
- Amplify quadrant (low reach + high engagement): {amplify_count} templates
- Boost quadrant (high reach + low engagement): {boost_count} templates
- Deprioritise quadrant (low reach + low engagement): {deprioritise_count} templates

Analysis period: {self.analysis_start_date} to {self.analysis_end_date}
"""

        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a marketing communications expert analyzing performance data.
Generate actionable recommendations in three categories:

START: New initiatives to begin (focus on untapped opportunities, scaling winners)
CONTINUE: Successful strategies to maintain (reinforce what's working)
STOP: Ineffective tactics to discontinue (eliminate waste, reallocate resources)

Keep each recommendation concise (1-2 sentences), specific, and data-driven.
Format your response as JSON with keys: "start", "continue", "stop"."""),
            ("human", context)
        ])

        try:
            from app.apps.non_chat.comms_compass.content_generation.llm_client import (
                get_comms_compass_llm,
            )

            llm = get_comms_compass_llm(
                model=InsightsSynthesisAgentConfig.NARRATIVE_MODEL,
                temperature=InsightsSynthesisAgentConfig.NARRATIVE_TEMPERATURE,
                max_tokens=InsightsSynthesisAgentConfig.NARRATIVE_MAX_TOKENS,
                timeout=InsightsSynthesisAgentConfig.NARRATIVE_TIMEOUT,
            )
            chain = prompt | llm
            response = chain.invoke({})

            # Parse JSON response
            content = getattr(response, "content", str(response))
            if isinstance(content, list):
                content = "".join(
                    c.get("text", str(c)) for c in content if isinstance(c, dict)
                ) or str(content)
            content = content.strip()
            # Remove markdown code blocks if present
            content = content.removeprefix("```json")
            content = content.removeprefix("```")
            content = content.removesuffix("```")
            content = content.strip()

            insights = json.loads(content)
            return insights

        except Exception:
            # Return fallback insights
            return {
                "start": f"Scale high-engagement content from the Amplify quadrant ({amplify_count} templates) by increasing send volume by 50%.",
                "continue": f"Maintain successful strategies that are driving {open_rate_current} open rate. Replicate winning themes from Continue quadrant ({continue_count} templates).",
                "stop": f"Discontinue or refresh underperforming content from the Boost quadrant ({boost_count} templates) to improve efficiency."
            }

    def _generate_leaderboard_html(
        self,
        benchmarking: dict,
        analysis_month: str = "",
        prev_month: str = "",
    ) -> str:
        """Generate Regional Leaderboard HTML from benchmarking data (matches Content Buddy)."""
        if not benchmarking or not benchmarking.get("leaderboard"):
            return ""

        COUNTRY_FLAGS: dict[str, str] = {
            "Singapore": "🇸🇬",
            "Malaysia": "🇲🇾",
            "Thailand": "🇹🇭",
            "Philippines": "🇵🇭",
            "Indonesia": "🇮🇩",
            "Vietnam": "🇻🇳",
            "Cambodia": "🇰🇭",
            "Myanmar": "🇲🇲",
        }
        country_flag = COUNTRY_FLAGS.get(benchmarking.get("your_country", ""), "🌍")

        or_leaderboard = sorted(
            benchmarking["leaderboard"],
            key=lambda c: c.get("open_rate", 0),
            reverse=True,
        )
        for i, c in enumerate(or_leaderboard):
            c["or_rank"] = i + 1
        stc_leaderboard = sorted(
            benchmarking["leaderboard"],
            key=lambda c: c.get("stc", 0),
            reverse=True,
        )
        for i, c in enumerate(stc_leaderboard):
            c["stc_rank"] = i + 1
        or_your_rank = next((c["or_rank"] for c in or_leaderboard if c.get("is_you")), 1)
        stc_your_rank = next((c["stc_rank"] for c in stc_leaderboard if c.get("is_you")), 1)
        stc_leader = stc_leaderboard[0] if stc_leaderboard else {}
        your_metrics = benchmarking.get("your_metrics", {})
        leader = benchmarking.get("leader", {})
        regional_avg = benchmarking.get("regional_avg", {})
        gaps = benchmarking.get("gaps", {})

        def render_row(countries: list, metric: str) -> str:
            rows = []
            for c in countries:
                rank = c.get("or_rank" if metric == "open_rate" else "stc_rank", 0)
                val = c.get("open_rate" if metric == "open_rate" else "stc", 0)
                growth = c.get("open_rate_growth" if metric == "open_rate" else "stc_growth")
                rank_change = c.get("or_rank_change" if metric == "open_rate" else "stc_rank_change", 0)
                is_you = c.get("is_you", False)
                row_style = "background: #fff3e0; font-weight: 600; color: #2c3e50;" if is_you else "color: #2c3e50;"
                if rank == 1:
                    badge = f'<span style="display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:50%;background:linear-gradient(135deg,#ffd700 0%,#ffed4e 100%);color:#d97706;font-weight:700;">{rank}</span>'
                elif rank == 2:
                    badge = f'<span style="display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:50%;background:linear-gradient(135deg,#c0c0c0 0%,#e8e8e8 100%);color:#6b7280;font-weight:700;">{rank}</span>'
                elif rank == 3:
                    badge = f'<span style="display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:50%;background:linear-gradient(135deg,#cd7f32 0%,#e6a15f 100%);color:#7c2d12;font-weight:700;">{rank}</span>'
                else:
                    badge = f'<span style="display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:50%;background:#f3f4f6;color:#6b7280;font-weight:700;">{rank}</span>'
                cf = COUNTRY_FLAGS.get(c.get("country", ""), "🌍")
                you_badge = '<span style="background:linear-gradient(135deg,#9333ea 0%,#a855f7 100%);color:white;padding:0.2rem 0.6rem;border-radius:12px;font-size:0.7625rem;font-weight:600;margin-left:0.5rem;">YOU</span>' if is_you else ""
                if rank_change < 0:
                    rc_badge = f'<span style="color:#2e7d32;font-size:0.8125rem;margin-left:0.3rem;font-weight:600;">↑ {abs(rank_change)}</span>'
                elif rank_change > 0:
                    rc_badge = f'<span style="color:#c62828;font-size:0.8125rem;margin-left:0.3rem;font-weight:600;">↓ {rank_change}</span>'
                else:
                    rc_badge = '<span style="color:#7f8c8d;font-size:0.8125rem;margin-left:0.3rem;font-weight:600;">—</span>'
                pp = ""
                if growth is not None:
                    col = "#2e7d32" if growth >= 0 else "#c62828"
                    sgn = "+" if growth >= 0 else ""
                    pp = f'<span style="color:{col};font-size:0.8125rem;margin-left:0.5rem;font-weight:600;">{sgn}{growth:.3f}pp</span>'
                rows.append(
                    f'<tr style="{row_style} border-bottom:1px solid #e0e0e0;">'
                    f'<td style="padding:1rem;text-align:center;color:#2c3e50;">{badge}</td>'
                    f'<td style="padding:1rem;color:#2c3e50;"><span style="font-size:1.3625rem;">{cf}</span> {c.get("country","")}{rc_badge}{you_badge}</td>'
                    f'<td style="padding:1rem;font-weight:600;color:#2c3e50;">{val:.3f}%{pp}</td></tr>'
                )
            return "\n".join(rows)

        or_rows = render_row(or_leaderboard, "open_rate")
        stc_rows = render_row(stc_leaderboard, "stc")

        or_gap_card = ""
        if or_your_rank == 1:
            or_gap_card = '<div class="gap-card" style="background:linear-gradient(135deg,#ffd700 0%,#ffed4e 100%);border-radius:12px;padding:1rem;box-shadow:0 2px 8px rgba(0,0,0,0.08);display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:120px;"><div style="font-size:2.0625rem;margin-bottom:0.3rem;">🏆</div><div style="font-size:1.2625rem;font-weight:700;color:#d97706;text-align:center;">You\'re the Leader!</div></div>'
        else:
            or_gap_card = f"""<div class="gap-card" style="background:white;border-radius:12px;padding:1rem;box-shadow:0 2px 8px rgba(0,0,0,0.08);">
                <div style="font-size:0.9125rem;color:#7f8c8d;margin-bottom:0.8rem;font-weight:500;">🥇 Gap to Leader</div>
                <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;margin-bottom:1rem;">
                    <div style="text-align:center;flex:1;"><div style="font-size:0.7625rem;color:#7f8c8d;margin-bottom:0.3rem;">{country_flag} {benchmarking.get("your_country","")}</div><div style="font-size:1.3625rem;font-weight:700;color:#2c3e50;">{your_metrics.get("open_rate",0):.3f}%</div></div>
                    <div style="font-size:1.5625rem;color:#e0e0e0;">→</div>
                    <div style="text-align:center;flex:1;"><div style="font-size:0.7625rem;color:#7f8c8d;margin-bottom:0.3rem;">{COUNTRY_FLAGS.get(leader.get("country",""),"🌍")} {leader.get("country","")}</div><div style="font-size:1.3625rem;font-weight:700;color:#2c3e50;">{leader.get("open_rate",0):.3f}%</div></div>
                </div>
                <div style="text-align:center;font-size:0.9125rem;color:#2c3e50;font-weight:500;">You are <span style="color:#c62828;font-weight:700;">{abs(leader.get("open_rate",0)-your_metrics.get("open_rate",0)):.3f}pp behind</span> the leader</div>
            </div>"""

        stc_gap_card = ""
        if stc_your_rank == 1:
            stc_gap_card = '<div class="gap-card" style="background:linear-gradient(135deg,#ffd700 0%,#ffed4e 100%);border-radius:12px;padding:1rem;box-shadow:0 2px 8px rgba(0,0,0,0.08);display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:120px;"><div style="font-size:2.0625rem;margin-bottom:0.3rem;">🏆</div><div style="font-size:1.2625rem;font-weight:700;color:#d97706;text-align:center;">You\'re the Leader!</div></div>'
        else:
            stc_gap_card = f"""<div class="gap-card" style="background:white;border-radius:12px;padding:1rem;box-shadow:0 2px 8px rgba(0,0,0,0.08);">
                <div style="font-size:0.9125rem;color:#7f8c8d;margin-bottom:0.8rem;font-weight:500;">🥇 Gap to Leader</div>
                <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;margin-bottom:1rem;">
                    <div style="text-align:center;flex:1;"><div style="font-size:0.7625rem;color:#7f8c8d;margin-bottom:0.3rem;">{country_flag} {benchmarking.get("your_country","")}</div><div style="font-size:1.3625rem;font-weight:700;color:#2c3e50;">{your_metrics.get("stc",0):.3f}%</div></div>
                    <div style="font-size:1.5625rem;color:#e0e0e0;">→</div>
                    <div style="text-align:center;flex:1;"><div style="font-size:0.7625rem;color:#7f8c8d;margin-bottom:0.3rem;">{COUNTRY_FLAGS.get(stc_leader.get("country",""),"🌍")} {stc_leader.get("country","")}</div><div style="font-size:1.3625rem;font-weight:700;color:#2c3e50;">{stc_leader.get("stc",0):.3f}%</div></div>
                </div>
                <div style="text-align:center;font-size:0.9125rem;color:#2c3e50;font-weight:500;">You are <span style="color:#c62828;font-weight:700;">{abs(stc_leader.get("stc",0)-your_metrics.get("stc",0)):.3f}pp behind</span> the leader</div>
            </div>"""

        to_avg_or = gaps.get("to_avg_open_rate", 0)
        to_avg_stc = gaps.get("to_avg_stc", 0)
        or_avg_card = f"""<div class="gap-card gap-card-avg" style="background:white;border-radius:12px;padding:1rem;box-shadow:0 2px 8px rgba(0,0,0,0.08);">
            <div style="font-size:0.9125rem;color:#7f8c8d;margin-bottom:0.8rem;font-weight:500;">📊 vs Regional Avg</div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;margin-bottom:1rem;">
                <div style="text-align:center;flex:1;"><div style="font-size:0.7625rem;color:#7f8c8d;margin-bottom:0.3rem;">{country_flag} {benchmarking.get("your_country","")}</div><div style="font-size:1.3625rem;font-weight:700;color:#2c3e50;">{your_metrics.get("open_rate",0):.3f}%</div></div>
                <div style="font-size:1.5625rem;color:#e0e0e0;">→</div>
                <div style="text-align:center;flex:1;"><div style="font-size:0.7625rem;color:#7f8c8d;margin-bottom:0.3rem;">Regional Avg</div><div style="font-size:1.3625rem;font-weight:700;color:#2c3e50;">{regional_avg.get("open_rate",0):.3f}%</div></div>
            </div>
            <div style="text-align:center;font-size:0.9125rem;color:#2c3e50;font-weight:500;">You are <span style="color:{"#2e7d32" if to_avg_or >= 0 else "#c62828"};font-weight:700;">{abs(to_avg_or):.3f}pp {"above" if to_avg_or >= 0 else "below"}</span> regional average</div>
        </div>"""
        stc_avg_card = f"""<div class="gap-card gap-card-avg" style="background:white;border-radius:12px;padding:1rem;box-shadow:0 2px 8px rgba(0,0,0,0.08);">
            <div style="font-size:0.9125rem;color:#7f8c8d;margin-bottom:0.8rem;font-weight:500;">📊 vs Regional Avg</div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;margin-bottom:1rem;">
                <div style="text-align:center;flex:1;"><div style="font-size:0.7625rem;color:#7f8c8d;margin-bottom:0.3rem;">{country_flag} {benchmarking.get("your_country","")}</div><div style="font-size:1.3625rem;font-weight:700;color:#2c3e50;">{your_metrics.get("stc",0):.3f}%</div></div>
                <div style="font-size:1.5625rem;color:#e0e0e0;">→</div>
                <div style="text-align:center;flex:1;"><div style="font-size:0.7625rem;color:#7f8c8d;margin-bottom:0.3rem;">Regional Avg</div><div style="font-size:1.3625rem;font-weight:700;color:#2c3e50;">{regional_avg.get("stc",0):.3f}%</div></div>
            </div>
            <div style="text-align:center;font-size:0.9125rem;color:#2c3e50;font-weight:500;">You are <span style="color:{"#2e7d32" if to_avg_stc >= 0 else "#c62828"};font-weight:700;">{abs(to_avg_stc):.3f}pp {"above" if to_avg_stc >= 0 else "below"}</span> regional average</div>
        </div>"""

        return f"""
        <div style="margin-bottom:3rem;">
            <h2 class="subsection-header">Regional Benchmarks</h2>
            <div style="display:flex;gap:0.5rem;margin-bottom:2rem;width:100%;flex-wrap:wrap;">
                <div style="background:transparent;flex:1;min-width:280px;">
                    <div class="leaderboard-card" style="background:white;border-radius:12px;overflow:hidden;box-shadow:0 4px 15px rgba(0,0,0,0.08);margin-bottom:1rem;transition:all 0.3s ease;">
                        <table style="width:100%;border-collapse:collapse;">
                            <thead style="background:linear-gradient(135deg,#9333ea 0%,#a855f7 100%);color:white;">
                                <tr>
                                    <th style="padding:1rem;text-align:center;font-weight:600;font-size:0.9625rem;">Rank</th><th style="padding:1rem;text-align:left;font-weight:600;font-size:0.9625rem;">Country</th><th style="padding:1rem;text-align:left;font-weight:600;font-size:0.9625rem;">Open Rate{f" (vs {prev_month})" if prev_month else ""}</th>
                                </tr>
                            </thead>
                            <tbody>{or_rows}</tbody>
                        </table>
                    </div>
                    <div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem;">{or_gap_card}{or_avg_card}</div>
                </div>
                <div style="background:transparent;flex:1;min-width:280px;">
                    <div class="leaderboard-card" style="background:white;border-radius:12px;overflow:hidden;box-shadow:0 4px 15px rgba(0,0,0,0.08);margin-bottom:1rem;transition:all 0.3s ease;">
                        <table style="width:100%;border-collapse:collapse;">
                            <thead style="background:linear-gradient(135deg,#9333ea 0%,#a855f7 100%);color:white;">
                                <tr>
                                    <th style="padding:1rem;text-align:center;font-weight:600;font-size:0.9625rem;">Rank</th><th style="padding:1rem;text-align:left;font-weight:600;font-size:0.9625rem;">Country</th><th style="padding:1rem;text-align:left;font-weight:600;font-size:0.9625rem;">STC{f" (vs {prev_month})" if prev_month else ""}</th>
                                </tr>
                            </thead>
                            <tbody>{stc_rows}</tbody>
                        </table>
                    </div>
                    <div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem;">{stc_gap_card}{stc_avg_card}</div>
                </div>
            </div>
        </div>
        """

    def _generate_executive_summary(
        self,
        open_rate_data: dict,
        stc_data: dict,
        content_variety_data: dict,
        continue_count: int,
        amplify_count: int,
        boost_count: int,
        deprioritise_count: int,
        executive_summary_insights: dict = None,
        analysis_month: str = "",
        volume_metrics: dict = None,
        benchmarking: dict | None = None,
    ) -> dict:
        """
        Generate executive summary with Start/Continue/Stop insights.
        Returns both structured insights and HTML for backward compatibility.
        """

        # Use executive_summary_insights from content_insights if available
        if executive_summary_insights and (executive_summary_insights.get("start") or executive_summary_insights.get("continue") or executive_summary_insights.get("stop")):
            scs_insights = executive_summary_insights
        else:
            # Fallback - no LLM call
            scs_insights = {
                "start": [
                    f"Scale high-engagement content from the Amplify quadrant ({amplify_count} templates) by increasing send volume.",
                    "Test Immediate Savings + Persuasive tone combinations that showed strong engagement.",
                    f"Improve messaging clarity in Boost quadrant ({boost_count} templates) with specific value propositions.",
                    "A/B test new content variations based on winning patterns from top performers."
                ],
                "continue": [
                    f"Replicate winning value proposition + tone combinations from Continue quadrant ({continue_count} star performers).",
                    "Keep using Convenience + Friendly tone combinations in top-performing content.",
                    "Continue personalized messaging approaches that drive both reach and engagement.",
                    "Replicate social trigger patterns that prompt user action."
                ],
                "stop": [
                    f"Discontinue underperforming content patterns from Deprioritise quadrant ({deprioritise_count} templates).",
                    "Avoid vague value propositions like 'up to X% off' that create uncertainty.",
                    "Stop using Formal + Exploration combinations that consistently underperform.",
                    "Reduce send frequency for content with declining engagement metrics."
                ]
        }

        # Load executive summary template (for backward compatibility)
        template_path = Path(__file__).parent / "templates" / "executive_summary_template.html"
        with open(template_path, encoding="utf-8") as f:
            template = f.read()

        # Helper function to format metric values
        def format_metric(value):
            if isinstance(value, (int, float)):
                if value >= 1000000:
                    return f"{value/1000000:.2f}M"
                if value >= 1000:
                    return f"{value/1000:.1f}K"
                return f"{value:,.0f}"
            return str(value)

        # Helper function: returns (trend_class, value_line, vs_label). "vs prev month" on 2nd line when value exists.
        def get_trend_info(mom_trend_str, is_pp=True):
            if not mom_trend_str or mom_trend_str == "N/A":
                return "neutral", "—", ""

            try:
                s = str(mom_trend_str).strip()
                m = re.search(r"([+-]?\d+\.?\d*)\s*(pp|%)", s)
                if m:
                    val, unit = m.group(1), m.group(2)
                    sep = "" if unit == "%" else " "
                    if float(val) > 0:
                        return "positive", f"↑ {val}{sep}{unit}", "vs prev month"
                    return "negative", f"↓ {val}{sep}{unit}", "vs prev month"
                v = s.replace("vs last month", "vs prev month").split(" vs ")[0].strip() or "—"
                return "neutral", v, "" if v == "—" else "vs prev month"
            except Exception:
                return "neutral", "—", ""

        # Extract current values and trends (formatted as "↓ -X.XXX pp vs prev month" - single arrow, 1 line)
        open_rate_current = open_rate_data.get("current_value", "N/A")
        open_rate_mom = open_rate_data.get("mom_trend", "N/A")
        open_rate_trend_class, open_rate_change, open_rate_vs = get_trend_info(open_rate_mom, is_pp=True)

        stc_current = stc_data.get("current_value", "N/A")
        stc_mom = stc_data.get("mom_trend", "N/A")
        stc_trend_class, stc_change, stc_vs = get_trend_info(stc_mom, is_pp=True)

        # Use volume_metrics from comms data when available; fallback to N/A
        vm = volume_metrics or {}
        sent_volume_current = vm.get("sent_volume_current", "N/A")
        sent_volume_change = vm.get("sent_volume_change", "N/A")
        def _to_trend_str(v):
            if v is None or v == "N/A":
                return "N/A"
            if isinstance(v, (int, float)):
                sign = "+" if v >= 0 else ""
                return f"{sign}{v:.1f}%"
            return str(v)

        sent_volume_trend_class, sent_volume_change_fmt, sent_volume_vs = get_trend_info(
            _to_trend_str(sent_volume_change), is_pp=False
        )

        opened_volume_current = vm.get("opened_volume_current", "N/A")
        opened_volume_change = vm.get("opened_volume_change", "N/A")
        opened_volume_trend_class, opened_volume_change_fmt, opened_volume_vs = get_trend_info(
            _to_trend_str(opened_volume_change), is_pp=False
        )

        total_sessions_current = vm.get("total_sessions_current", "N/A")
        total_sessions_change = vm.get("total_sessions_change", "N/A")
        total_sessions_trend_class, total_sessions_change_fmt, total_sessions_vs = get_trend_info(
            _to_trend_str(total_sessions_change), is_pp=False
        )

        unique_content_current = str(content_variety_data.get("unique_count", "N/A"))
        unique_content_change = vm.get("unique_content_change", "N/A")
        unique_content_trend_class, unique_content_change_fmt, unique_content_vs = get_trend_info(
            _to_trend_str(unique_content_change), is_pp=False
        )

        # Helper function to generate HTML list items from SCS insights
        def generate_scs_items_html(
            items: list,
            fallback: str = "No items available",
        ) -> str:
            if not items:
                return f"<li>{fallback}</li>"
            html_items = []
            for item in items:
                if isinstance(item, str):
                    html_items.append(f"<li>{item}</li>")
                elif isinstance(item, dict):
                    # Handle structured items (shouldn't happen in executive_summary but just in case)
                    action = item.get("action", str(item))
                    html_items.append(f"<li>{action}</li>")
                else:
                    html_items.append(f"<li>{item!s}</li>")
            return "\n                ".join(html_items)

        # Generate HTML for Start/Continue/Stop items (contextual fallbacks when empty)
        start_items_html = generate_scs_items_html(
            scs_insights.get("start", []),
            fallback="Analyze performance gaps and identify new opportunities to improve engagement metrics.",
        )
        continue_items_html = generate_scs_items_html(
            scs_insights.get("continue", []),
            fallback="Maintain successful strategies that are driving positive results and regional competitiveness.",
        )
        stop_items_html = generate_scs_items_html(
            scs_insights.get("stop", []),
            fallback="Discontinue low-performing tactics that are not contributing to key engagement goals.",
        )

        # Generate leaderboard HTML when benchmarking data is available
        leaderboard_html = self._generate_leaderboard_html(benchmarking or {})

        # Fill template
        filled_template = template.format(
            # Analysis period
            analysis_month=analysis_month or "N/A",

            # Open Rate
            open_rate_current=open_rate_current,
            open_rate_mom_change=open_rate_change,
            open_rate_vs_label=open_rate_vs,
            open_rate_trend_class=open_rate_trend_class,

            # STC
            stc_current=stc_current,
            stc_mom_change=stc_change,
            stc_vs_label=stc_vs,
            stc_trend_class=stc_trend_class,

            # Sent Volume
            sent_volume_current=sent_volume_current,
            sent_volume_mom_change=sent_volume_change_fmt,
            sent_volume_vs_label=sent_volume_vs,
            sent_volume_trend_class=sent_volume_trend_class,

            # Opened Volume
            opened_volume_current=opened_volume_current,
            opened_volume_mom_change=opened_volume_change_fmt,
            opened_volume_vs_label=opened_volume_vs,
            opened_volume_trend_class=opened_volume_trend_class,

            # Total Sessions
            total_sessions_current=total_sessions_current,
            total_sessions_mom_change=total_sessions_change_fmt,
            total_sessions_vs_label=total_sessions_vs,
            total_sessions_trend_class=total_sessions_trend_class,

            # Unique Content
            unique_content_current=unique_content_current,
            unique_content_mom_change=unique_content_change_fmt,
            unique_content_vs_label=unique_content_vs,
            unique_content_trend_class=unique_content_trend_class,

            # Start/Continue/Stop items
            start_items_html=start_items_html,
            continue_items_html=continue_items_html,
            stop_items_html=stop_items_html,

            # Leaderboard (Regional Leaderboard section)
            leaderboard_html=leaderboard_html,
        )

        # Return both structured insights and HTML (for backward compatibility)
        return {
            "html": filled_template,
            "structured": scs_insights
        }
