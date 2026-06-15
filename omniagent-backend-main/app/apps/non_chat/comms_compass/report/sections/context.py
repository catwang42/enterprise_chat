"""
Shared data bag passed to every section renderer.

``ReportContext`` is populated once by the orchestrator (report service) and
handed to every ``ReportSection.render()`` call.  Section renderers should
treat it as read-only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd


@dataclass
class ReportContext:
    """All data needed by any section renderer."""

    # ── Identity / filters ──
    country: str = ""
    vertical: str = ""
    product_offering: str = ""
    analysis_start_date: str = ""
    analysis_end_date: str = ""

    # ── Pre-computed insights (from comms engagement agent) ──
    open_rate_data: dict = field(default_factory=dict)
    stc_data: dict = field(default_factory=dict)
    volume_metrics: dict = field(default_factory=dict)
    content_variety: dict = field(default_factory=dict)
    what_this_means: str = ""

    # ── Executive summary / SCS ──
    executive_summary: dict = field(default_factory=dict)

    # ── Charts (Plotly JSON strings or HTML table strings) ──
    open_rate_chart_monthly: str = ""
    stc_chart_monthly: str = ""
    open_rate_chart_monthly_alt: str = ""
    stc_chart_monthly_alt: str = ""
    open_rate_mom_table: str = ""
    stc_mom_table: str = ""
    scatter_plot_chart: str = ""

    # ── Content deep-dive ──
    content_data_status: str = "full"  # "full" | "limited" | "insufficient"
    content_count: int = 0
    content_date_range: str = ""
    quadrant_analysis_df: Any = field(default_factory=lambda: pd.DataFrame())
    quadrants: dict = field(default_factory=dict)
    key_takeaway: str = ""

    # ── Benchmarking / leaderboard ──
    benchmarking: dict | None = None
