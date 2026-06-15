"""
Top40 Impact Scorecard service layer.

Contains orchestration logic for fetching and processing Midas metrics,
helpers for formatting database objects into API responses, and period
computation utilities for the multi-cycle reporting model.
"""

import json
import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from dateutil.relativedelta import relativedelta

from app.apps.non_chat.top40.midas_client import MidasClient, MetricDataRequest

logger = logging.getLogger(__name__)


# ==================== Dimension Helpers ====================


def _build_where_from_kv(kv: Dict[str, Any]) -> Optional[Dict]:
    """Convert a dimension-filter mapping into a Midas WHERE filter envelope.

    Value semantics (mirrors the v2 spec):

    * **string** → equality: ``vertical = 'EnterpriseMart'``
    * **list of strings** → IN: ``user_type IN ('PAX', 'DAX')``
    * Multiple keys → joined with AND.
    """
    if not kv:
        return None
    parts = []
    for k, v in kv.items():
        if isinstance(v, list):
            vals = ", ".join(f"'{item}'" for item in v)
            parts.append(f"{k} IN ({vals})")
        else:
            parts.append(f"{k} = '{v}'")
    return {"where": {"expr": " AND ".join(parts)}}


def parse_midas_dimensions(
    raw: Any,
) -> "tuple[List[str], Optional[Dict], List[Dict], Dict[str, Any]]":
    """Parse a ``midas_dimensions`` JSONB value.

    Returns a 4-tuple:

    ``(path_b_dims, path_b_filters, path_a_items, path_a_kv_filters)``

    +--------------------+--------------------------------------------------+
    | Return value       | Meaning                                          |
    +====================+==================================================+
    | ``path_b_dims``    | Flat list of extra dimension key strings for the |
    |                    | single-call Path B (legacy).                     |
    +--------------------+--------------------------------------------------+
    | ``path_b_filters`` | Midas WHERE envelope for Path B, or ``None``.    |
    +--------------------+--------------------------------------------------+
    | ``path_a_items``   | Ordered list of ``{key, displayOrder}`` dicts    |
    |                    | for Path A (v2 multi-dimension).  Non-empty      |
    |                    | signals callers to use Path A.                   |
    +--------------------+--------------------------------------------------+
    | ``path_a_kv_filters``  | Plain ``{param: value}`` AND conditions for  |
    |                    | every Path A Midas call.                         |
    +--------------------+--------------------------------------------------+

    Supported input formats
    -----------------------
    * ``None / []`` — no dimensions configured; all four values are empty/None.
    * **Legacy list of strings** – ``["metric_time_1mo"]``
      → Path B only; treated as extra grouping keys, no filters.
    * **V2 object** – ``{"dimensions": [{"key": "vertical", "displayOrder": 0}],
      "dimensionFilters": {"vertical": "EnterpriseMart"}}``
      → Path A; ``path_a_items`` is populated, Path B fields are empty.
    """
    if not raw:
        return [], None, [], {}

    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return [], None, [], {}

    if isinstance(raw, list):
        if not raw:
            return [], None, [], {}
        # List of {key, displayOrder} dicts → Path A.
        if isinstance(raw[0], dict):
            sorted_items = sorted(raw, key=lambda d: d.get("displayOrder", 0))
            return [], None, sorted_items, {}
        # Plain list of strings → Path B extra dimension keys.
        return [d for d in raw if isinstance(d, str)], None, [], {}

    if isinstance(raw, dict):
        dims_field = raw.get("dimensions", [])
        dimension_filters: Dict[str, str] = raw.get("dimensionFilters") or {}

        # V2 object: dimensions is a list of {key, displayOrder} dicts.
        if dims_field and isinstance(dims_field[0], dict):
            # Sort by displayOrder so downstream code can rely on order.
            sorted_items = sorted(dims_field, key=lambda d: d.get("displayOrder", 0))
            return [], None, sorted_items, dimension_filters

        # Transitional: dimensions is still a list of strings but wrapped in a dict.
        # Treat as Path B with optional shorthand filters.
        legacy_dims: List[str] = dims_field if isinstance(dims_field, list) else []
        filters_field: Any = raw.get("filters") or raw.get("dimensionFilters")
        if not filters_field:
            return legacy_dims, None, [], {}
        if isinstance(filters_field, dict) and ("where" in filters_field or "having" in filters_field):
            return legacy_dims, filters_field, [], {}
        if isinstance(filters_field, dict):
            return legacy_dims, _build_where_from_kv(filters_field), [], {}

    return [], None, [], {}


# ==================== Formatting Helpers ====================


def format_metric_value(value: float, unit_type: Optional[str]) -> Optional[str]:
    """
    Format a raw numeric metric value into a human-readable string.

    Percentage convention:
      - Midas always returns percentage values as decimal fractions → always multiply × 100
        (e.g. 0.013647 → "1.36%", 4.175 → "417.60%", 0.5245 → "52.45%")

    Args:
        value:     Raw numeric value from Midas or the DB.
        unit_type: One of 'percentage', 'currency', 'number', 'duration', or None.

    Returns:
        Formatted string, or None if value is None.
    """
    if value is None:
        return None
    try:
        if unit_type == "percentage":
            pct = value * 100
            # Use extra decimal places for very small percentages to avoid "0.00%"
            decimals = 4 if abs(pct) < 0.01 else 2
            return f"{pct:.{decimals}f}%"
        elif unit_type == "currency":
            return f"${value:,.2f}"
        elif unit_type == "number":
            abs_val = abs(value)
            # Integer counts: always use comma notation for full precision
            if value == int(value):
                return f"{int(value):,}"
            elif abs_val >= 1_000_000:
                return f"{value / 1_000_000:.2f}M"
            elif abs_val >= 1_000:
                return f"{value / 1_000:.1f}K"
            else:
                return f"{value:.4f}"
        elif unit_type == "duration":
            return f"{value:.2f}"
        else:
            # Fallback: round to 6 significant figures
            return str(round(value, 6))
    except Exception:
        return None


# ==================== Response Formatters ====================


def format_updated_at(updated_at) -> Optional[str]:
    """Safely format a datetime to ISO 8601. Never raises."""
    if updated_at is None:
        return None
    try:
        return updated_at.isoformat() + "Z" if hasattr(updated_at, "isoformat") else str(updated_at)
    except Exception:
        return None


def format_monthly_actual(row, unit_type: Optional[str] = None) -> Dict[str, Any]:
    """
    Format a Top40SuccessMetric ORM row into the monthlyActuals item shape.

    If ``actual_formatted`` or ``expected_formatted`` are null in the DB, they are
    computed on the fly from the raw value + ``unit_type`` so the frontend always
    receives a non-null formatted string when a value is present.
    """
    actual_value = float(row.actual_value) if row.actual_value is not None else None
    expected_value = float(row.expected_value) if row.expected_value is not None else None

    actual_formatted = row.actual_formatted or format_metric_value(actual_value, unit_type)
    expected_formatted = row.expected_formatted or format_metric_value(expected_value, unit_type)

    result = {
        "period": row.period,
        "expectedValue": expected_value,
        "expectedFormatted": expected_formatted,
        "actualValue": actual_value,
        "actualFormatted": actual_formatted,
        # Structured per-line values for Path A (multi-dimension) metrics.
        # [{label, rawValue, formatted}, ...] or None for Path B metrics.
        "dimensionActuals": getattr(row, "dimension_actuals", None),
        "source": row.source,
        "updatedAt": format_updated_at(row.updated_at),
    }

    # Multiple Midas URLs support: Include per-URL dimension values if available
    dimension_actuals_per_url = getattr(row, "dimension_actuals_per_url", None)
    if dimension_actuals_per_url:
        result["dimensionActualsPerUrl"] = dimension_actuals_per_url

    return result


def format_initiative(
    initiative,
    metrics: List,
    monthly_actuals_map: Optional[Dict[int, List]] = None,
    previous_impact_health_flag_map: Optional[Dict[int, Optional[str]]] = None,
) -> Dict[str, Any]:
    """
    Format an initiative ORM object with its metrics for an API response.

    Args:
        initiative: Top40Initiative ORM instance.
        metrics: List of Top40Metric ORM instances for this initiative.
        monthly_actuals_map: Optional dict mapping metric_id → list of
            Top40SuccessMetric rows (already ordered by period ASC).
            When provided, each metric includes a ``monthlyActuals`` array.
        previous_impact_health_flag_map: Optional dict mapping initiative_id →
            impact_health_flag from the previous period's snapshot.  When
            provided, each initiative includes a ``previousImpactHealthFlag``
            field.
    """
    if monthly_actuals_map is None:
        monthly_actuals_map = {}

    return {
        "id": initiative.id,
        "initiative": initiative.initiative,
        "tfLead": initiative.tf_lead,
        "spillover": initiative.spillover,
        "initiativePhase": initiative.initiative_phase,
        "pm": initiative.pm,
        "pa": initiative.pa,
        "paEmail": getattr(initiative, "pa_email", None),
        # Feature 2 — AOP flags (legacy booleans retained for backward compat)
        "isAopInitiative": getattr(initiative, "is_aop_initiative", False),
        "aopVerticals": getattr(initiative, "aop_verticals", []) or [],
        # Multi-year AOP and lifecycle tracking (legacy boolean retained for backward compat)
        "isAopFuture": getattr(initiative, "is_aop_future", False),
        # AOP tri-state enum (migration 073)
        "aopImpact": getattr(initiative, "aop_impact", None),
        "aopFutureImpact": getattr(initiative, "aop_future_impact", None),
        "impactTrackingState": getattr(initiative, "impact_tracking_state", "Active"),
        "garnetImpact": getattr(initiative, "garnet_impact", None),
        "successMetrics": [
            {
                "metricId": m.id,
                "name": m.metric_name,
                "baseline": m.baseline,
                "target": m.target,
                "midasMetricUrl": m.midas_metric_url,
                "midasMetricId": getattr(m, "midas_metric_id", None),
                # Feature 1 — multi-dimensional Midas URLs
                "midasDimensions": getattr(m, "midas_dimensions", None),
                # Feature 2 — multiple Midas URLs per metric (migration 069)
                "midasSecondaryUrl": getattr(m, "midas_secondary_url", None),
                "midasSecondaryMetricId": getattr(m, "midas_secondary_metric_id", None),
                "allowMultipleMidasUrls": getattr(m, "allow_multiple_midas_urls", False),
                "midasDimensionsPerUrl": getattr(m, "midas_dimensions_per_url", None),
                # New fields (migration 047)
                "unitType": getattr(m, "unit_type", None),
                "aggregationType": getattr(m, "aggregation_type", "latest"),
                "hasMidasMetric": getattr(m, "has_midas_metric", True),
                # Period-based actuals
                "monthlyActuals": [
                    format_monthly_actual(row, unit_type=getattr(m, "unit_type", None))
                    for row in monthly_actuals_map.get(m.id, [])
                ],
                # Revision tracking
                "originalBaseline": getattr(m, "original_baseline", None),
                "originalTarget": getattr(m, "original_target", None),
                "baselineRevisedAt": format_updated_at(getattr(m, "baseline_revised_at", None)),
                "targetRevisedAt": format_updated_at(getattr(m, "target_revised_at", None)),
                "isLive": getattr(m, "is_live", False),
                "lastUpdated": format_updated_at(
                    getattr(m, "updated_at", None) or getattr(m, "created_at", None)
                ),
                # Deprecated fields — kept during frontend transition
                "expectedJan26": m.expected_jan26,
                "actualsJan26": m.actuals_jan26,
            }
            for m in metrics
        ],
        "impactHealthFlag": initiative.impact_health_flag,
        "impactSummary": initiative.impact_summary,
        "previousImpactHealthFlag": (previous_impact_health_flag_map or {}).get(initiative.id),
    }


def format_reporting_cycle(cycle, include_last_complete: bool = False, monthly_refresh_day: int = 6) -> Dict[str, Any]:
    """
    Format a Top40ReportingCycle ORM object for an API response.

    Note: currentPeriod is now dynamically computed as the current calendar month,
    not read from the database. lastCompletePeriod respects the monthly_refresh_day
    configuration to determine when new month data becomes available.

    Args:
        cycle: Top40ReportingCycle ORM instance
        include_last_complete: Whether to include lastCompletePeriod field
        monthly_refresh_day: Day of month when data refreshes (default: 6)
    """
    from datetime import datetime

    # Compute current period dynamically as current calendar month
    today = datetime.now()
    current_period_dynamic = today.strftime("%Y-%m")

    data: Dict[str, Any] = {
        "id": cycle.id,
        "name": cycle.name,
        "half": cycle.half,
        "year": cycle.year,
        "startMonth": cycle.start_month,
        "endMonth": cycle.end_month,
        "baselineMonth": cycle.baseline_month,
        "baselineLabel": cycle.baseline_label,
        "targetLabel": cycle.target_label,
        "currentPeriod": current_period_dynamic,  # Dynamic: current calendar month
        "isActive": cycle.is_active,
    }
    if include_last_complete:
        # lastCompletePeriod respects monthly_refresh_day configuration
        data["lastCompletePeriod"] = compute_last_complete_period(today, monthly_refresh_day)
    return data


# ==================== Period Utilities ====================


def compute_last_complete_period(current_date: datetime, monthly_refresh_day: int) -> str:
    """
    Return the last completed period based on current date and monthly refresh day.

    Logic:
    - If current day < monthly_refresh_day: return 2 months back (sustaining previous month data)
    - If current day >= monthly_refresh_day: return 1 month back (new month data available)

    Example (monthly_refresh_day = 6):
    - April 1 (day 1 < 6) → '2026-02' (show Feb, March not ready yet)
    - April 6 (day 6 >= 6) → '2026-03' (show March, data refreshed)
    - April 10 (day 10 >= 6) → '2026-03' (show March)

    Args:
        current_date: Current datetime to evaluate
        monthly_refresh_day: Day of month when new data becomes available (1-28)

    Returns:
        Period string in 'YYYY-MM' format
    """
    current_day = current_date.day

    if current_day < monthly_refresh_day:
        # Before refresh day: show 2 months back (sustaining previous month)
        target_date = current_date - relativedelta(months=2)
    else:
        # On or after refresh day: show 1 month back (new month available)
        target_date = current_date - relativedelta(months=1)

    return target_date.strftime("%Y-%m")


def compute_cycle_periods(start_month: str, current_period: str) -> List[str]:
    """
    Return all YYYY-MM strings from start_month up to and including current_period.

    Example: start_month='2026-01', current_period='2026-03'
             → ['2026-01', '2026-02', '2026-03']
    """
    sy, sm = start_month.split("-")
    cy, cm = current_period.split("-")
    start_dt = datetime(int(sy), int(sm), 1)
    end_dt = datetime(int(cy), int(cm), 1)

    periods = []
    cursor = start_dt
    while cursor <= end_dt:
        periods.append(cursor.strftime("%Y-%m"))
        cursor += relativedelta(months=1)
    return periods


# ==================== Top40 Service ====================


class Top40Service:
    """Orchestration logic for Top40 Midas API integration."""

    @staticmethod
    def extract_metric_id_from_url(url: str) -> Optional[str]:
        """
        Extract the metric identifier from a Midas metric URL.

        Handles all common URL shapes:
            https://metrics.example.com/metrics/food_go_gmv_penetration/definition
            https://metrics.example.com/metrics/food_go_gmv_penetration
            https://metrics.example.com/metrics/food_go_gmv_penetration/trends?tr=90d
        All → "food_go_gmv_penetration"
        """
        if not url:
            return None
        # Do not require a trailing slash — stop at /, ?, #, or end of string.
        match = re.search(r"/metrics/([^/?#\s]+)", url)
        return match.group(1) if match else None

    @staticmethod
    def period_to_dates(period: str) -> tuple[str, str]:
        """
        Convert a period string (e.g. '2025-12') to (start_date, end_date) in YYYY-MM-DD.

        Returns the full calendar month range.
        """
        year, month = period.split("-")
        start = datetime(int(year), int(month), 1)
        end = start + relativedelta(months=1) - relativedelta(days=1)
        return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

    @staticmethod
    async def fetch_metric_dimensions(metric_id: str) -> Dict[str, Any]:
        """
        Discover available dimension breakdowns for a Midas metric.

        The Midas Maneki API does not yet expose a dedicated dimensions endpoint,
        so this method returns an empty list as a placeholder.  When the Midas
        team provides the exact path, replace the body below with the real call.
        """
        try:
            # TODO: replace with the real Midas dimensions API once available.
            # e.g. GET /maneki/metrics/{metric_id}/dimensions
            logger.info(f"Dimension discovery requested for metric: {metric_id}")
            return {"success": True, "data": []}
        except Exception as e:
            logger.error(f"Error fetching dimensions for {metric_id}: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    @staticmethod
    async def fetch_metric_data(
        metric_id: str,
        start_date: str,
        end_date: str,
        session_id: Optional[str],
        query_dimensions: Optional[List[str]] = None,
        midas_filters: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """Fetch a single metric's data from the Midas API for a given date range.

        Args:
            metric_id: The Midas metric name / URL slug.
            start_date: Inclusive start date (``YYYY-MM-DD``).
            end_date: Inclusive end date (``YYYY-MM-DD``); one day is added
                internally because Midas uses a half-open ``[from, to)`` range.
            session_id: Optional session token (kept for auth parity).
            query_dimensions: Extra dimensions to group by in Midas (e.g.
                ``["metric_time_1mo", "vertical"]``).  ``metric_time_1mo`` is
                always added by the ``time_keyword="month"`` shortcut, so
                passing it here is harmless but redundant.
            midas_filters: Optional filter envelope in Midas format, e.g.
                ``{"where": {"expr": "vertical = 'EnterpriseMart'"}}``.  Produced
                by :func:`parse_midas_dimensions`.
        """
        try:
            # Midas uses a half-open interval [from_date, to_date), so add one day to include
            # the full end_date.
            from_date_iso = f"{start_date}T00:00:00Z"
            to_date_iso = (
                datetime.strptime(end_date, "%Y-%m-%d") + relativedelta(days=1)
            ).strftime("%Y-%m-%dT00:00:00Z")

            client = MidasClient()
            # Strip metric_time_* entries — the time_keyword="month" shortcut adds
            # metric_time_1mo automatically; duplicating it causes Midas errors.
            extra_dims = [
                d for d in (query_dimensions or [])
                if not d.startswith("metric_time_")
            ]
            request = MetricDataRequest(
                metric_name=metric_id,
                query_dimensions=extra_dims,
                from_date=from_date_iso,
                to_date=to_date_iso,
                time_keyword="month",
                filters=midas_filters,
                cache=False,
            )

            result = await client.get_metric_data(request)

            if isinstance(result, dict) and result.get("success") is False:
                return result

            return {"success": True, "data": result}

        except Exception as e:
            logger.error(f"Error fetching metric {metric_id}: {e}", exc_info=True)
            return {"success": False, "error": str(e), "code": "FETCH_ERROR"}

    @staticmethod
    def _extract_dimension_rows(
        data: Any,
        metric_id: str,
        dim_keys: List[str],
    ) -> List[tuple]:
        """Extract all (dim_values_tuple, metric_value) pairs from a tabular Midas response.

        Uses the cumulative date range strategy, so the response may contain
        rows for multiple months.  Only the rows matching the **latest**
        timestamp are returned so callers always get the most-recent period.

        Args:
            data: Raw Midas API response dict with ``schema`` and ``rows``.
            metric_id: Midas metric name — used to identify the value column.
            dim_keys: Ordered list of dimension key names to extract from each row.

        Returns:
            List of ``(dim_values, metric_value)`` tuples — one per row at the
            latest timestamp.  ``dim_values`` is a tuple of strings in the same
            order as ``dim_keys``.  Returns ``[]`` when the response is empty
            or cannot be parsed.
        """
        if not isinstance(data, dict) or "schema" not in data or "rows" not in data:
            return []

        columns = [col.get("name", "") for col in data.get("schema", {}).get("columns", [])]
        rows = data.get("rows", [])
        if not rows or not columns:
            return []

        # Locate column index for each requested dimension key (case-insensitive).
        dim_indices: List[int] = []
        for key in dim_keys:
            for i, col in enumerate(columns):
                if col.lower() == key.lower():
                    dim_indices.append(i)
                    break

        # Locate the metric value column and any timestamp column.
        time_idx: int = -1
        metric_idx: int = -1
        dim_idx_set = set(dim_indices)
        for i, col in enumerate(columns):
            col_lower = col.lower()
            if "time" in col_lower or "date" in col_lower:
                time_idx = i
            elif col_lower == metric_id.lower() and metric_idx == -1:
                metric_idx = i
        # Fallback: first non-dim, non-time column.
        if metric_idx == -1:
            for i, col in enumerate(columns):
                if i not in dim_idx_set and ("time" not in col.lower() and "date" not in col.lower()):
                    metric_idx = i
                    break

        if metric_idx == -1:
            return []

        # With cumulative date ranges Midas may return rows for multiple months;
        # keep only the latest timestamp.
        latest_rows = rows
        if time_idx != -1:
            try:
                max_ts = max(str(r[time_idx]) for r in rows if r[time_idx] is not None)
                latest_rows = [r for r in rows if str(r[time_idx]) == max_ts]
            except (ValueError, IndexError):
                pass

        result = []
        for row in latest_rows:
            metric_val = row[metric_idx] if metric_idx < len(row) else None
            if metric_val is None:
                continue
            dim_vals = tuple(
                str(row[i]) if i < len(row) else "" for i in dim_indices
            )
            result.append((dim_vals, metric_val))

        return result

    @staticmethod
    def _extract_raw_value(
        data: Any,
        metric_id: str,
        extra_dimension_names: Optional[List[str]] = None,
    ) -> Any:
        """Extract the most-recent raw metric value from a Midas API response dict.

        Works for both the ``{schema, rows}`` tabular format and the legacy
        ``{value, data: [...]}`` envelope.  Returns ``None`` when no value can
        be found.
        """
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                return None

        if not isinstance(data, dict):
            return None

        if "schema" in data and "rows" in data:
            rows = data.get("rows", [])
            columns = [col.get("name") for col in data.get("schema", {}).get("columns", [])]

            if not rows:
                return None

            value_idx = -1
            timestamp_idx = -1
            dim_names_lower = {d.lower() for d in (extra_dimension_names or [])}

            for idx, col_name in enumerate(columns):
                col_lower = col_name.lower()
                if "time" in col_lower or "date" in col_lower:
                    timestamp_idx = idx
                elif col_lower == metric_id.lower():
                    value_idx = idx
                    break
                elif col_lower not in dim_names_lower:
                    value_idx = idx

            non_null_rows = [r for r in rows if value_idx != -1 and r[value_idx] is not None]
            candidate_rows = non_null_rows if non_null_rows else rows

            if timestamp_idx != -1:
                try:
                    candidate_rows = sorted(candidate_rows, key=lambda r: str(r[timestamp_idx]))
                except Exception:
                    pass

            row = candidate_rows[-1]
            value = row[value_idx] if value_idx != -1 else None
            if value is None and len(row) > 0:
                value = row[-1]
            return value

        # Legacy dict envelope.
        value = data.get("value")
        if value is None and isinstance(data.get("data"), list) and data["data"]:
            first = data["data"][0]
            if isinstance(first, dict):
                value = first.get("value") or first.get("metric_value")
        return value

    @staticmethod
    async def fetch_metrics_batch(
        metrics: List,
        session_id: Optional[str],
    ) -> Dict[str, Any]:
        """Fetch multiple Midas metrics across multiple periods in batch.

        Uses a **cumulative/running date range** per period: the ``from`` date is
        always the cycle start (``periods[0]``) and the ``to`` date advances to
        ``period + 1 month``.

        Two execution paths are supported, selected per metric request:

        **Path A** (v2 multi-dimension) — when ``metric_request.path_a_items`` is
        non-empty.  One Midas call per period groups by **all** dimension keys
        simultaneously; every response row becomes one ``dimensionActuals`` entry.
        Example period entry (multi-row)::

            {"rawValue": None, "actualFormatted": "PASSENGER FOOD: 66.24%\n...", ...}

        For a single-dimension metric with a single filter value (e.g. MAC EnterpriseMart),
        the result collapses to one row and ``rawValue`` is set to the scalar::

            {"rawValue": 0.0385, "actualFormatted": "EnterpriseMart: 3.85%", ...}

        **Path B** (single-URL, legacy) — when ``path_a_items`` is empty.  One
        Midas call covers all periods for the metric URL.  ``rawValue`` is
        numeric.  Example period entry::

            {"rawValue": 0.0385, "value": "3.85%", ...}

        Args:
            metrics: List of objects with ``metricUrl``, ``periods``, and
                optional ``path_a_items`` / ``path_a_filters`` attributes.
            session_id: Optional session token (kept for auth parity).

        Returns::

            {
                "data": {
                    "<metric_url>": {
                        "2026-01": {"rawValue": 0.04, "value": "4%", ...},
                        "2026-02": {"rawValue": None, "actualFormatted": "...", ...}
                    }
                },
                "errors": {"<key>": {"error": "...", "code": "..."}}
            }
        """
        results: Dict[str, Any] = {}
        errors: Dict[str, Any] = {}

        for metric_request in metrics:
            metric_url = metric_request.metricUrl
            periods = metric_request.periods

            metric_id = Top40Service.extract_metric_id_from_url(metric_url)
            if not metric_id:
                errors[metric_url] = {"error": "Invalid metric URL", "code": "INVALID_URL"}
                continue

            cycle_start_date, _ = Top40Service.period_to_dates(periods[0])

            # ── Path A: v2 multi-dimension ────────────────────────────────────
            # One Midas call is made per period with ALL dimension keys grouped
            # together.  The response is a tabular cross-product; every row
            # becomes one entry in dimensionActuals.
            path_a_items: List[Dict] = getattr(metric_request, "path_a_items", None) or []
            path_a_kv: Dict[str, str] = getattr(metric_request, "path_a_filters", None) or {}

            if path_a_items:
                where_filter = _build_where_from_kv(path_a_kv)
                path_a_unit_type: Optional[str] = getattr(metric_request, "path_a_unit_type", None)
                all_dim_keys = [
                    item.get("key", "").strip()
                    for item in path_a_items
                    if item.get("key", "").strip()
                ]
                metric_data: Dict[str, Any] = {}

                if not all_dim_keys:
                    errors[metric_url] = {"error": "No valid dimension keys in path_a_items", "code": "NO_DIM_KEYS"}
                    continue

                for period in periods:
                    _, period_end_date = Top40Service.period_to_dates(period)
                    try:
                        result = await Top40Service.fetch_metric_data(
                            metric_id,
                            cycle_start_date,
                            period_end_date,
                            session_id,
                            query_dimensions=all_dim_keys,
                            midas_filters=where_filter,
                        )
                        if not result.get("success"):
                            logger.warning(
                                f"Path A fetch failed {metric_id} period={period}: "
                                f"{result.get('error')}"
                            )
                            errors[f"{metric_url}:{period}"] = {
                                "error": result.get("error"),
                                "code": "PATH_A_ERROR",
                            }
                            continue

                        dim_rows = Top40Service._extract_dimension_rows(
                            result.get("data", {}), metric_id, all_dim_keys
                        )
                        if not dim_rows:
                            logger.warning(
                                f"Path A no rows {metric_id} period={period}"
                            )
                            continue

                        lines: List[str] = []
                        dim_actuals: List[Dict[str, Any]] = []
                        for dim_vals, value in dim_rows:
                            # Label = dimension column values joined with a space.
                            # Single-dim case: just the one value (e.g. "EnterpriseMart").
                            label = " ".join(dim_vals)
                            raw_float: Optional[float] = None
                            try:
                                raw_float = float(value)
                                formatted_val = (
                                    format_metric_value(raw_float, path_a_unit_type)
                                    or str(value)
                                )
                            except (TypeError, ValueError):
                                formatted_val = str(value)
                            lines.append(f"{label}: {formatted_val}")
                            dim_actuals.append(
                                {
                                    "label": label,
                                    "rawValue": raw_float,
                                    "formatted": formatted_val,
                                }
                            )

                        # Preserve a scalar rawValue only when the response collapses
                        # to a single row (e.g. MAC EnterpriseMart: vertical = 'EnterpriseMart').
                        # Multi-row results have no meaningful aggregate.
                        single_raw = dim_actuals[0]["rawValue"] if len(dim_actuals) == 1 else None
                        metric_data[period] = {
                            "rawValue": single_raw,
                            "value": str(single_raw) if single_raw is not None else None,
                            "actualFormatted": "\n".join(lines),
                            "dimensionActuals": dim_actuals,
                            "unit": "",
                            "timestamp": "",
                        }

                    except Exception as e:
                        logger.error(
                            f"Error in Path A fetch {metric_id} period={period}: {e}"
                        )
                        errors[f"{metric_url}:{period}"] = {
                            "error": str(e),
                            "code": "PATH_A_FETCH_ERROR",
                        }

                if metric_data:
                    results[metric_url] = metric_data
                else:
                    errors[metric_url] = {
                        "error": "No data retrieved for any period (Path A)",
                        "code": "NO_DATA",
                    }
                continue  # skip Path B for this metric

            # ── Path B: single-URL fetch (existing logic) ─────────────────────
            req_dimensions: List[str] = getattr(metric_request, "dimensions", None) or []
            req_filters: Optional[Dict] = getattr(metric_request, "filters", None)

            metric_data = {}
            for period in periods:
                try:
                    _, period_end_date = Top40Service.period_to_dates(period)
                    result = await Top40Service.fetch_metric_data(
                        metric_id,
                        cycle_start_date,
                        period_end_date,
                        session_id,
                        query_dimensions=req_dimensions,
                        midas_filters=req_filters,
                    )

                    if not result.get("success"):
                        logger.warning(
                            f"Failed to fetch {metric_id} for {period}: {result.get('error')}"
                        )
                        continue

                    data = result.get("data", {})

                    if isinstance(data, str):
                        try:
                            data = json.loads(data)
                        except json.JSONDecodeError:
                            errors[f"{metric_url}:{period}"] = {
                                "error": f"Unexpected Midas response format: {data[:200]}",
                                "code": "PARSE_ERROR",
                            }
                            continue

                    if isinstance(data, dict) and data.get("success") is False:
                        errors[f"{metric_url}:{period}"] = {
                            "error": data.get("error_message", "Midas query failed"),
                            "code": "MIDAS_QUERY_FAILED",
                        }
                        continue

                    value = Top40Service._extract_raw_value(data, metric_id, req_dimensions)

                    # Preserve legacy unit/timestamp fields from the dict envelope.
                    unit = ""
                    timestamp = ""
                    if isinstance(data, dict) and "schema" not in data:
                        unit = data.get("unit", "")
                        timestamp = data.get("timestamp", "")
                        if not timestamp and isinstance(data.get("data"), list) and data["data"]:
                            first = data["data"][0]
                            if isinstance(first, dict):
                                timestamp = (
                                    first.get("timestamp")
                                    or first.get("metric_time_1mo")
                                    or ""
                                )

                    if value is None:
                        errors[f"{metric_url}:{period}"] = {
                            "error": "Midas returned no usable metric value",
                            "code": "NO_VALUE",
                        }
                        continue

                    metric_data[period] = {
                        "value": str(value),
                        "rawValue": value,
                        "unit": unit,
                        "timestamp": timestamp,
                    }

                except Exception as e:
                    logger.error(f"Error fetching {metric_id} for {period}: {e}")
                    errors[f"{metric_url}:{period}"] = {"error": str(e), "code": "FETCH_ERROR"}

            if metric_data:
                results[metric_url] = metric_data
            else:
                errors[metric_url] = {"error": "No data retrieved for any period", "code": "NO_DATA"}

        return {"data": results, "errors": errors}


# ==================== Scheduled Slack Reminders ====================

def _calculate_days_until_deadline(deadline_day: int) -> Optional[int]:
    """
    Calculate days until deadline from today.

    Args:
        deadline_day: Day of month for deadline (1-28)

    Returns:
        Number of days until deadline, or None if already passed this month
    """
    import pytz
    from datetime import datetime as dt
    from calendar import monthrange

    sgt = pytz.timezone('Asia/Singapore')
    now_sgt = dt.now(sgt)
    current_day = now_sgt.day
    current_year = now_sgt.year
    current_month = now_sgt.month

    # Check if deadline day is valid for current month
    days_in_month = monthrange(current_year, current_month)[1]
    if deadline_day > days_in_month:
        return None

    # Calculate days remaining
    if current_day <= deadline_day:
        return deadline_day - current_day
    else:
        return None  # Deadline already passed this month


def _should_send_reminder(days_remaining: int, config) -> bool:
    """
    Check if reminder should be sent based on days remaining and config.

    Args:
        days_remaining: Days until deadline
        config: NotificationConfig instance

    Returns:
        True if reminder should be sent
    """
    if days_remaining == 7 and config.reminder_days_7:
        return True
    elif days_remaining == 3 and config.reminder_days_3:
        return True
    elif days_remaining == 1 and config.reminder_days_1:
        return True
    elif days_remaining == 0 and config.reminder_day_of:
        return True
    return False


def format_deadline_date(deadline_day: int, cycle) -> str:
    """
    Format deadline date for display in Slack reminder.
    Returns format: "February 2026 Data Reminder"

    The period being reminded about is based on monthly_refresh_day, not deadline_day.
    - Before monthly_refresh_day: reminding about data from 2 months back
    - On/after monthly_refresh_day: reminding about data from 1 month back

    Args:
        deadline_day: Day of month for deadline (not used for period calculation)
        cycle: Reporting cycle instance

    Returns:
        Formatted period reminder string
    """
    from datetime import datetime
    from calendar import month_name
    from dateutil.relativedelta import relativedelta
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import Top40Repository

    now = datetime.now()

    # Get monthly_refresh_day from config
    session = SessionLocal()
    try:
        repo = Top40Repository(session)
        from app.storage.models import DataCycleConfig
        config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
        monthly_refresh_day = config.monthly_refresh_day if config else 6
    finally:
        session.close()

    # Determine the target data period based on monthly_refresh_day
    # This matches the logic in compute_last_complete_period
    if now.day < monthly_refresh_day:
        # Before refresh day: reminding about data from 2 months back
        target_date = now - relativedelta(months=2)
    else:
        # On/after refresh day: reminding about data from 1 month back
        target_date = now - relativedelta(months=1)

    month = month_name[target_date.month]
    year = target_date.year

    return f"{month} {year} Data Reminder"


async def send_scheduled_reminder() -> dict:
    """
    Check if deadline reminder should be sent and send it.
    Called by periodic scheduler.

    Returns:
        Dict with reminder status
    """
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import Top40Repository
    from app.apps.non_chat.top40.slack_service import TopXSlackService

    logger.info("[TopX] Checking if deadline reminder should be sent...")

    result = {
        "sent": False,
        "days_remaining": None,
        "reason": None,
    }

    try:
        session = SessionLocal()

        try:
            repo = Top40Repository(session)

            # Get notification config
            config = repo.get_notification_config()
            if not config or not config.slack_enabled:
                logger.warning("[TopX] Slack not enabled - skipping reminder")
                result["reason"] = "Slack not enabled"
                return result

            # Calculate days until deadline
            days_remaining = _calculate_days_until_deadline(config.deadline_day)
            if days_remaining is None:
                logger.debug("[TopX] Deadline has passed or is invalid for this month")
                result["reason"] = "Deadline passed or invalid"
                return result

            result["days_remaining"] = days_remaining

            # Check if reminder should be sent
            if not _should_send_reminder(days_remaining, config):
                logger.debug(f"[TopX] No reminder configured for {days_remaining} days before deadline")
                result["reason"] = f"No reminder for {days_remaining} days"
                return result

            # Get active cycle
            cycle = repo.get_active_reporting_cycle()
            if not cycle:
                logger.warning("[TopX] No active reporting cycle - skipping reminder")
                result["reason"] = "No active cycle"
                return result

            # Check reminder channel is configured
            if not config.slack_reminder_channel_id:
                logger.warning("[TopX] Slack reminder channel not configured - skipping reminder")
                result["reason"] = "Reminder channel not configured"
                return result

            # Get incomplete initiatives
            incomplete = repo.get_incomplete_initiatives(cycle.id)

            # Build initiative data
            initiative_data = []
            for init in incomplete:
                missing = []
                if not init.impact_health_flag or init.impact_health_flag == "Not Filled":
                    missing.append("Impact Health Flag")
                if not init.impact_summary or init.impact_summary.strip() == "":
                    missing.append("Impact Summary")

                if missing:
                    initiative_data.append({
                        "id": init.id,
                        "name": init.initiative,
                        "pa_email": init.pa_email or "",
                        "tf_lead": init.tf_lead or "",
                        "missing_items": missing
                    })

            if not initiative_data:
                logger.info("[TopX] No incomplete initiatives - skipping reminder")
                result["reason"] = "No incomplete initiatives"
                return result

            # Send reminder
            slack_service = TopXSlackService()
            deadline_date = format_deadline_date(config.deadline_day, cycle)

            logger.info(f"[TopX] Sending {days_remaining}-day deadline reminder for {len(initiative_data)} initiatives")
            slack_result = await slack_service.send_reminder_with_initiatives(
                channel=config.slack_reminder_channel_id,
                template=config.slack_template_reminder,
                cycle_name=cycle.name,
                deadline_date=deadline_date,
                initiatives=initiative_data,
                days_remaining=days_remaining,
                deadline_day=config.deadline_day,
                triggered_by=None  # Automated
            )

            if slack_result.get("ok"):
                logger.info(f"✅ [TopX] Deadline reminder sent successfully (message ts: {slack_result.get('ts')})")
                result["sent"] = True
                result["reason"] = "Success"
                result["initiative_count"] = len(initiative_data)
            else:
                logger.error(f"❌ [TopX] Failed to send reminder: {slack_result.get('error')}")
                result["reason"] = f"Slack error: {slack_result.get('error')}"

            return result

        finally:
            session.close()

    except Exception as e:
        logger.error(f"[TopX] Error sending deadline reminder: {e}", exc_info=True)
        result["reason"] = f"Exception: {str(e)}"
        return result
