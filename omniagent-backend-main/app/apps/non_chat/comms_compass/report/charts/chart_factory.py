"""
Unified public API for creating report charts.

Wraps the existing ``VisualizationAgent`` methods and produces ``ChartOutput``
objects for interactive web rendering (Plotly).

Usage::

    factory = ChartFactory(country="Singapore")
    output = factory.line_chart(df, metric_type="open_rate")
    html = output.to_web_html()       # Plotly embed
"""

from __future__ import annotations

import math

import pandas as pd
import plotly.graph_objects as go

from ..styles.chart_theme import CHART_THEME, plotly_font
from .chart_output import ChartOutput


class ChartFactory:
    """Creates ``ChartOutput`` instances for every chart type in the report."""

    def __init__(self, country: str | None = None):
        self.country = country

    # ─── Line charts ─────────────────────────────────────────────────

    def line_chart(
        self,
        df: pd.DataFrame,
        metric_type: str,
        date_format: str = "%b %Y",
    ) -> ChartOutput:
        """Trend line chart (country vs regional)."""
        json_str = self._build_line_chart(df, metric_type, date_format)
        return ChartOutput(plotly_json=json_str)

    def line_chart_with_title(
        self,
        df: pd.DataFrame,
        metric_type: str,
        date_format: str = "%b %Y",
        chart_title: str = "",
    ) -> ChartOutput:
        """Annotated trend line chart with inline labels."""
        json_str = self._build_line_chart_with_title(df, metric_type, date_format, chart_title)
        return ChartOutput(plotly_json=json_str)

    # ─── Bar charts ──────────────────────────────────────────────────

    def mom_bar_chart(
        self,
        df: pd.DataFrame,
        metric_type: str,
        chart_title: str = "",
    ) -> ChartOutput:
        """Month-over-month grouped bar chart."""
        json_str = self._build_mom_bar_chart(df, metric_type, chart_title)
        return ChartOutput(plotly_json=json_str)

    # ─── Scatter chart ───────────────────────────────────────────────

    def scatter_chart(
        self,
        quadrant_analysis_df: pd.DataFrame,
    ) -> ChartOutput:
        """Content performance scatter plot with quadrant colours."""
        json_str = self._build_scatter_chart(quadrant_analysis_df)
        return ChartOutput(plotly_json=json_str)

    # ─── Comparison tables (HTML, not a chart) ───────────────────────

    def comparison_table(
        self,
        df: pd.DataFrame,
        metric_type: str,
    ) -> ChartOutput:
        """MoM comparison HTML table."""
        html = self._build_mom_table(df, metric_type)
        return ChartOutput(html_table=html)

    # ─── Convenience: generate all comms charts at once ──────────────

    def generate_all_comms_charts(
        self,
        monthly_df: pd.DataFrame | None,
        l2m_df: pd.DataFrame | None,
    ) -> dict[str, ChartOutput]:
        """Produce a dict of chart outputs keyed by chart name."""
        charts: dict[str, ChartOutput] = {}

        if monthly_df is not None and not monthly_df.empty:
            charts["open_rate_trend_monthly"] = self.line_chart(monthly_df, "open_rate")
            charts["stc_trend_monthly"] = self.line_chart(monthly_df, "stc")

            title_prefix = f"{self.country} vs Regional" if self.country else "Country vs Regional"
            charts["open_rate_trend_monthly_alt"] = self.line_chart_with_title(
                monthly_df, "open_rate", chart_title=title_prefix,
            )
            charts["stc_trend_monthly_alt"] = self.line_chart_with_title(
                monthly_df, "stc", chart_title=title_prefix,
            )

        if l2m_df is not None and not l2m_df.empty:
            charts["open_rate_mom_table"] = self.comparison_table(l2m_df, "open_rate")
            charts["stc_mom_table"] = self.comparison_table(l2m_df, "stc")
            charts["open_rate_mom_chart_alt"] = self.mom_bar_chart(l2m_df, "open_rate", "Open Rate: MoM Comparison")
            charts["stc_mom_chart_alt"] = self.mom_bar_chart(l2m_df, "stc", "STC: MoM Comparison")

        return charts

    # ══════════════════════════════════════════════════════════════════
    #  Private builders (ported from VisualizationAgent, using theme)
    # ══════════════════════════════════════════════════════════════════

    def _metric_config(self, metric_type: str) -> tuple[str, str, str] | None:
        mapping = {
            "open_rate": ("openrate", "Open Rate", "%"),
            "stc": ("stc", "STC", "%"),
        }
        return mapping.get(metric_type)

    def _build_line_chart(
        self, df: pd.DataFrame, metric_type: str, date_format: str,
    ) -> str | None:
        cfg = self._metric_config(metric_type)
        if cfg is None:
            return None
        metric_col, y_title, ticksuffix = cfg
        try:
            required_cols = ["trigger_date", metric_col, "country"]
            if not all(c in df.columns for c in required_cols):
                return None
            df_sorted = df.sort_values("trigger_date").copy()
            df_sorted["trigger_date"] = pd.to_datetime(df_sorted["trigger_date"])
            df_sorted = df_sorted.dropna(subset=required_cols)
            if len(df_sorted) == 0:
                return None
            df_sorted["date_label"] = df_sorted["trigger_date"].dt.strftime(date_format)

            fig = go.Figure()
            df_regional = df_sorted[df_sorted["country"] == "<Regional>"]
            if not df_regional.empty:
                fig.add_trace(go.Scatter(
                    x=df_regional["date_label"].tolist(),
                    y=df_regional[metric_col].tolist(),
                    mode="lines+markers",
                    name="Regional",
                    line=dict(color=CHART_THEME["line_regional"], width=3, dash="dash"),
                    marker=dict(size=8, color=CHART_THEME["line_regional"]),
                ))
            if self.country:
                df_country = df_sorted[df_sorted["country"] == self.country]
                if not df_country.empty:
                    fig.add_trace(go.Scatter(
                        x=df_country["date_label"].tolist(),
                        y=df_country[metric_col].tolist(),
                        mode="lines+markers",
                        name=self.country,
                        line=dict(color=CHART_THEME["accent"], width=3),
                        marker=dict(size=10, color=CHART_THEME["accent"]),
                    ))
            fig.update_layout(
                title=None,
                autosize=False, width=606, height=338,
                font=plotly_font(size=12, color="#111111"),
                plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
                xaxis=dict(title="", showgrid=False, tickangle=-45),
                yaxis=dict(
                    title=y_title, tickformat=".3f", ticksuffix=ticksuffix,
                    side="left", showgrid=True, gridcolor=CHART_THEME["grid_color"],
                    minor=dict(showgrid=False),
                ),
                margin=dict(l=10, r=10, t=10, b=10),
                hovermode="x unified",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
            )
            return fig.to_json()
        except Exception:
            return None

    def _build_line_chart_with_title(
        self, df: pd.DataFrame, metric_type: str, date_format: str, chart_title: str,
    ) -> str | None:
        cfg = self._metric_config(metric_type)
        if cfg is None:
            return None
        metric_col, y_title, ticksuffix = cfg
        try:
            required_cols = ["trigger_date", metric_col, "country"]
            if not all(c in df.columns for c in required_cols):
                return None
            df_sorted = df.sort_values("trigger_date").copy()
            df_sorted["trigger_date"] = pd.to_datetime(df_sorted["trigger_date"])
            df_sorted = df_sorted.dropna(subset=required_cols)
            if len(df_sorted) == 0:
                return None
            df_sorted["date_label"] = df_sorted["trigger_date"].dt.strftime(date_format)

            fig = go.Figure()
            country_flag = _get_country_flag(self.country) if self.country else "🌐"

            df_regional = df_sorted[df_sorted["country"] == "<Regional>"]
            regional_last_y = regional_last_x = None
            if not df_regional.empty:
                regional_last_y = df_regional[metric_col].tolist()[-1]
                regional_last_x = df_regional["date_label"].tolist()[-1]
                fig.add_trace(go.Scatter(
                    x=df_regional["date_label"].tolist(),
                    y=df_regional[metric_col].tolist(),
                    mode="lines+markers", name="Regional",
                    line=dict(color=CHART_THEME["line_regional"], width=3, dash="dash"),
                    marker=dict(size=8, color=CHART_THEME["line_regional"]),
                    showlegend=False,
                ))
            if self.country:
                df_country = df_sorted[df_sorted["country"] == self.country]
                country_last_y = country_last_x = None
                if not df_country.empty:
                    country_last_y = df_country[metric_col].tolist()[-1]
                    country_last_x = df_country["date_label"].tolist()[-1]
                    fig.add_trace(go.Scatter(
                        x=df_country["date_label"].tolist(),
                        y=df_country[metric_col].tolist(),
                        mode="lines+markers", name=self.country,
                        line=dict(color=CHART_THEME["accent"], width=3),
                        marker=dict(size=10, color=CHART_THEME["accent"]),
                        showlegend=False,
                    ))

            annotations = []
            if regional_last_y is not None:
                annotations.append(dict(
                    x=regional_last_x, y=regional_last_y, xanchor="left", yanchor="middle",
                    text="  <b>🌐 Regional</b>",
                    font=plotly_font(size=14, color=CHART_THEME["line_regional"]),
                    showarrow=False, xshift=10,
                ))
            if self.country and country_last_y is not None:
                annotations.append(dict(
                    x=country_last_x, y=country_last_y, xanchor="left", yanchor="middle",
                    text=f"  <b>{country_flag} {self.country}</b>",
                    font=plotly_font(size=14, color=CHART_THEME["accent"]),
                    showarrow=False, xshift=10,
                ))

            fig.update_layout(
                title=dict(
                    text=f"<b>{chart_title}</b>",
                    font=plotly_font(size=16, color=CHART_THEME["accent"]),
                    x=0.5, xanchor="center",
                ),
                autosize=False, width=1125, height=563,
                font=plotly_font(size=12, color="#111111"),
                plot_bgcolor=CHART_THEME["bg_transparent"],
                paper_bgcolor=CHART_THEME["bg_transparent"],
                xaxis=dict(title="", showgrid=False, tickangle=0),
                yaxis=dict(
                    title=y_title, tickformat=".3f", ticksuffix=ticksuffix,
                    side="left", showgrid=True, gridcolor=CHART_THEME["grid_color"],
                    minor=dict(showgrid=False),
                ),
                margin=dict(l=10, r=10, t=40, b=10),
                hovermode="x unified",
                showlegend=False,
                annotations=annotations,
            )
            return fig.to_json()
        except Exception:
            return None

    def _build_mom_bar_chart(
        self, df: pd.DataFrame, metric_type: str, chart_title: str,
    ) -> str | None:
        cfg = self._metric_config(metric_type)
        if cfg is None:
            return None
        metric_col, _, _ = cfg
        y_title = "Open Rate (%)" if metric_type == "open_rate" else "STC (%)"
        try:
            if df.empty:
                return None
            df_copy = df.copy()
            df_copy["trigger_date"] = pd.to_datetime(df_copy["trigger_date"])
            df_copy = df_copy.sort_values("trigger_date")

            unique_months = df_copy["trigger_date"].dt.to_period("M").unique()
            if len(unique_months) < 2:
                return None
            prev_month = unique_months[-2]
            curr_month = unique_months[-1]
            prev_label = prev_month.strftime("%b %Y")
            curr_label = curr_month.strftime("%b %Y")

            df_prev = df_copy[df_copy["trigger_date"].dt.to_period("M") == prev_month]
            df_curr = df_copy[df_copy["trigger_date"].dt.to_period("M") == curr_month]

            countries = [c for c in df_copy["country"].unique() if c != "<Regional>"]
            countries.append("<Regional>")

            prev_values, curr_values, labels = [], [], []
            for country in countries:
                labels.append("Regional" if country == "<Regional>" else country)
                pv = df_prev[df_prev["country"] == country][metric_col].values
                cv = df_curr[df_curr["country"] == country][metric_col].values
                prev_values.append(pv[0] if len(pv) > 0 else 0)
                curr_values.append(cv[0] if len(cv) > 0 else 0)

            fig = go.Figure()
            fig.add_trace(go.Bar(
                name=prev_label, x=labels, y=prev_values,
                marker_color=CHART_THEME["line_regional"],
                text=[f"{v:.3f}%" for v in prev_values], textposition="outside",
            ))
            fig.add_trace(go.Bar(
                name=curr_label, x=labels, y=curr_values,
                marker_color=CHART_THEME["accent"],
                text=[f"{v:.3f}%" for v in curr_values], textposition="outside",
            ))
            fig.update_layout(
                title=dict(text=chart_title, font=plotly_font(size=14, color=CHART_THEME["text_color"])),
                barmode="group",
                autosize=False, width=606, height=425,
                font=plotly_font(size=11, color="#111111"),
                plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
                xaxis=dict(title="", showgrid=False),
                yaxis=dict(
                    title=y_title, tickformat=".3f", ticksuffix="%",
                    showgrid=True, gridcolor=CHART_THEME["grid_color"],
                ),
                margin=dict(l=10, r=10, t=10, b=10),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
            )
            return fig.to_json()
        except Exception:
            return None

    def _build_scatter_chart(
        self, quadrant_analysis_df: pd.DataFrame,
    ) -> str | None:
        """Build scatter Plotly JSON."""
        try:
            if quadrant_analysis_df is None or quadrant_analysis_df.empty:
                return None, None
            df = quadrant_analysis_df.copy()
            required_cols = ["sent_count", "open_rate", "quadrant", "push_title", "push_message"]
            if not all(c in df.columns for c in required_cols):
                return None, None
            df["sent_count"] = pd.to_numeric(df["sent_count"], errors="coerce")
            df["open_rate"] = pd.to_numeric(df["open_rate"], errors="coerce")
            df = df.dropna(subset=["sent_count", "open_rate", "quadrant"])
            df = df[(df["sent_count"] > 0) & (df["open_rate"] > 0)]
            if len(df) == 0:
                return None, None

            sent_threshold = (
                df["sent_threshold"].iloc[0]
                if "sent_threshold" in df.columns and not df.empty
                else df["sent_count"].median()
            )
            or_threshold = (
                df["open_rate_threshold"].iloc[0]
                if "open_rate_threshold" in df.columns and not df.empty
                else df["open_rate"].median()
            )

            quad_colors = CHART_THEME["quadrant_colors"]
            fig = go.Figure()

            for quadrant, color in quad_colors.items():
                qdf = df[df["quadrant"] == quadrant]
                if qdf.empty:
                    continue
                hover_texts = []
                for _, row in qdf.iterrows():
                    hover_texts.append(
                        f"<b>Title:</b> {row.get('push_title', 'N/A')}<br>"
                        f"<b>Message:</b> {row.get('push_message', 'N/A')}<br>"
                        f"<b>Value Proposition:</b> {row.get('value_proposition', 'N/A')}<br>"
                        f"<b>Primary Tone:</b> {row.get('primary_tone', 'N/A')}<br>"
                        f"<b>Quadrant:</b> {row['quadrant']}<br>"
                        f"<b>Sent Volume:</b> {row['sent_count']:,.0f}<br>"
                        f"<b>Opened Volume:</b> {row.get('opened_count', 0):,.0f}<br>"
                        f"<b>Open Rate:</b> {row['open_rate']:.2%}<br>"
                    )
                fig.add_trace(go.Scatter(
                    x=qdf["sent_count"].tolist(), y=qdf["open_rate"].tolist(),
                    mode="markers", name=quadrant,
                    marker=dict(size=10, color=color, opacity=0.7, line=dict(width=1, color="#fff")),
                    hovertemplate="%{text}<extra></extra>", text=hover_texts,
                ))

            max_sent = df["sent_count"].max()
            min_sent = df["sent_count"].min()
            min_or = df["open_rate"].min()
            max_or = df["open_rate"].max()

            fig.add_vline(x=sent_threshold, line_dash="dash", line_color="rgba(100,100,100,0.5)", line_width=2)
            fig.add_hline(y=or_threshold, line_dash="dash", line_color="rgba(100,100,100,0.5)", line_width=2)

            log_max_or = math.log10(max_or)
            log_min_sent = math.log10(min_sent)

            fig.add_trace(go.Scatter(
                x=[sent_threshold * 1.3], y=[10 ** (log_max_or * 0.95)],
                mode="text", text=[f"Sent Threshold: {sent_threshold:,.0f}"],
                textposition="middle left", textfont=plotly_font(size=12, color=CHART_THEME["text_color"]),
                showlegend=False, hoverinfo="skip",
            ))
            fig.add_trace(go.Scatter(
                x=[10 ** (log_min_sent * 1.1)], y=[or_threshold * 1.3],
                mode="text", text=[f"Open Rate Threshold: {or_threshold:.3%}"],
                textposition="middle right", textfont=plotly_font(size=12, color=CHART_THEME["text_color"]),
                showlegend=False, hoverinfo="skip",
            ))

            fig.update_layout(
                xaxis=dict(
                    title=dict(text="Sent Volume (Log Scale)", font=plotly_font(size=14)),
                    type="log", showgrid=True, gridcolor=CHART_THEME["grid_color"],
                    minor=dict(showgrid=False), tickfont=plotly_font(size=11),
                    automargin=True, exponentformat="SI", showexponent="all", nticks=6,
                ),
                yaxis=dict(
                    title=dict(text="Open Rate (Log Scale)", font=plotly_font(size=14)),
                    type="log", showgrid=True, gridcolor=CHART_THEME["grid_color"],
                    minor=dict(showgrid=False), tickfont=plotly_font(size=11),
                    automargin=True, tickformat=".1%", exponentformat="none", nticks=6,
                ),
                height=700, width=1225, autosize=False,
                hovermode="closest",
                hoverlabel=dict(bgcolor="white", font=plotly_font(size=12), align="left"),
                legend=dict(
                    orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5,
                    font=plotly_font(size=15),
                ),
                plot_bgcolor=CHART_THEME["bg_transparent"],
                paper_bgcolor=CHART_THEME["bg_transparent"],
                font=plotly_font(size=12, color=CHART_THEME["text_color"]),
                margin=dict(l=20, r=20, t=20, b=20),
            )

            return fig.to_json()
        except Exception:
            return None

    def _build_mom_table(
        self, df: pd.DataFrame, metric_type: str,
    ) -> str | None:
        """Build MoM comparison HTML table."""
        try:
            if df.empty:
                return None
            required_cols = ["trigger_date", "country", "total_sent", "total_opened"]
            if metric_type == "open_rate":
                required_cols.append("openrate")
            elif metric_type == "stc":
                required_cols.extend(["stc", "total_sessions"])
            if not all(c in df.columns for c in required_cols):
                return None

            df_copy = df.copy()
            df_copy["trigger_date"] = pd.to_datetime(df_copy["trigger_date"])
            df_copy = df_copy.sort_values("trigger_date")
            unique_dates = df_copy["trigger_date"].dt.to_period("M").unique()
            if len(unique_dates) < 2:
                return None

            prev_month = unique_dates[0]
            current_month = unique_dates[1]
            df_prev = df_copy[df_copy["trigger_date"].dt.to_period("M") == prev_month]
            df_current = df_copy[df_copy["trigger_date"].dt.to_period("M") == current_month]

            if not self.country:
                return None

            rows_data: list[tuple] = []
            country_prev = df_prev[df_prev["country"] == self.country]
            country_current = df_current[df_current["country"] == self.country]
            regional_prev = df_prev[df_prev["country"] == "<Regional>"]
            regional_current = df_current[df_current["country"] == "<Regional>"]

            if not country_prev.empty and not country_current.empty:
                if metric_type == "stc":
                    prev_volume = country_prev["total_sessions"].iloc[0]
                    curr_volume = country_current["total_sessions"].iloc[0]
                    row_label = "Total Sessions"
                else:
                    prev_volume = country_prev["total_sent"].iloc[0]
                    curr_volume = country_current["total_sent"].iloc[0]
                    row_label = "Sent Volume"
                change_pct = (curr_volume - prev_volume) / prev_volume * 100 if prev_volume > 0 else 0
                rows_data.append((row_label, prev_volume, curr_volume, change_pct, "% change"))

            if not country_prev.empty and not country_current.empty:
                prev_opened = country_prev["total_opened"].iloc[0]
                curr_opened = country_current["total_opened"].iloc[0]
                change_pct = (curr_opened - prev_opened) / prev_opened * 100 if prev_opened > 0 else 0
                rows_data.append(("Opened Volume", prev_opened, curr_opened, change_pct, "% change"))

            metric_col = "openrate" if metric_type == "open_rate" else "stc"
            row_label = "Open Rate" if metric_type == "open_rate" else "STC"

            if not country_prev.empty and not country_current.empty:
                pv = country_prev[metric_col].iloc[0]
                cv = country_current[metric_col].iloc[0]
                rows_data.append((row_label, pv, cv, cv - pv, "%"))

            regional_label = f"{row_label} (Regional)"
            if not regional_prev.empty and not regional_current.empty:
                pv = regional_prev[metric_col].iloc[0]
                cv = regional_current[metric_col].iloc[0]
                rows_data.append((regional_label, pv, cv, cv - pv, "%"))

            prev_str = prev_month.strftime("%b %Y")
            curr_str = current_month.strftime("%b %Y")

            html = (
                '<div style="overflow-x:auto;display:flex;justify-content:center;width:100%;">'
                '<table class="report-table" style="max-width:700px;">'
                "<thead><tr>"
                '<th style="text-align:left;">Metric</th>'
                f'<th style="text-align:right;">{prev_str}</th>'
                f'<th style="text-align:right;">{curr_str}</th>'
                '<th style="text-align:right;">Change</th>'
                "</tr></thead><tbody>"
            )

            for label, pv, cv, change, suffix in rows_data:
                if suffix == "%":
                    ps, cs, ch = f"{pv:.3f}%", f"{cv:.3f}%", f"{change:+.3f}pp"
                elif suffix == "% change":
                    ps, cs, ch = f"{pv:,.0f}", f"{cv:,.0f}", f"{change:+.1f}%"
                else:
                    ps, cs, ch = f"{pv:.2f}", f"{cv:.2f}", f"{change:+.2f}"

                color = CHART_THEME["color_positive"] if change >= 0 else CHART_THEME["color_negative"]
                html += (
                    "<tr>"
                    f'<td style="font-weight:500;">{label}</td>'
                    f'<td style="text-align:right;">{ps}</td>'
                    f'<td style="text-align:right;font-weight:600;">{cs}</td>'
                    f'<td style="text-align:right;color:{color};font-weight:600;">{ch}</td>'
                    "</tr>"
                )

            html += "</tbody></table></div>"
            return html
        except Exception:
            return None

def _get_country_flag(country: str) -> str:
    flag_map = {
        "Malaysia": "🇲🇾", "Singapore": "🇸🇬", "Thailand": "🇹🇭",
        "Indonesia": "🇮🇩", "Philippines": "🇵🇭", "Vietnam": "🇻🇳",
        "Cambodia": "🇰🇭", "Myanmar": "🇲🇲",
    }
    return flag_map.get(country, "🌏")
