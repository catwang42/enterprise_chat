"""
TopX Newsletter Service — data assembly, HTML render, and PDF export.

Flow:
  1. build_newsletter_sections(cycle_id, period, db)  → sections dict
  2. render_newsletter_html(sections_data)             → HTML string
  3. render_newsletter_pdf(html_content)               → PDF bytes
"""

import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from jinja2 import Environment, FileSystemLoader
from sqlalchemy.orm import Session

from app.core.config import app_config
from app.storage.top40_repository import Top40Repository

logger = logging.getLogger(__name__)

# Absolute path to the templates directory (same package)
_TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "templates")


# ---------------------------------------------------------------------------
# Period helpers
# ---------------------------------------------------------------------------

def _prev_period(period: str) -> str:
    """'2026-03' → '2026-02'"""
    year, month = int(period[:4]), int(period[5:7])
    if month == 1:
        return f"{year - 1}-12"
    return f"{year}-{month - 1:02d}"


def _format_period_label(period: str) -> str:
    """'2026-04' → "Apr'26" """
    from calendar import month_abbr
    year, month = int(period[:4]), int(period[5:7])
    return f"{month_abbr[month]}'{str(year)[2:]}"


def _format_data_date(period: str) -> str:
    """Return rough 'data as of' date string: 15th of the month after period."""
    from calendar import month_name
    year, month = int(period[:4]), int(period[5:7])
    if month == 12:
        next_month, next_year = 1, year + 1
    else:
        next_month, next_year = month + 1, year
    return f"{month_name[next_month]} 15, {next_year}"


# ---------------------------------------------------------------------------
# Per-initiative formatting
# ---------------------------------------------------------------------------

def _get_actual_for_period(
    actuals: List,   # List[Top40SuccessMetric]
    period: str,
) -> Optional[str]:
    """Return the `actual_value` for a specific period string, as a plain str."""
    for row in actuals:
        if row.period == period:
            val = row.actual_value
            return str(val) if val is not None else None
    return None


def _format_metric_value(raw: Optional[str], metric_name: str) -> str:
    """
    Format a raw Decimal string into a human-readable display value.

    Heuristics based on metric_name keywords:
    - contains '%' or 'rate' or 'penetration' or 'coverage' → treat as ratio/percent
    - contains '$' or 'cost' or 'spend' or 'revenue' or 'gmv' → currency
    - otherwise → smart decimal trimming
    """
    if raw is None:
        return "—"
    try:
        f = float(raw)
    except (ValueError, TypeError):
        return raw

    name_lower = metric_name.lower()
    is_pct_ratio = any(k in name_lower for k in ("rate", "penetration", "coverage", "%", "pesr", "adoption", "compliant", "x-sell"))
    is_currency = any(k in name_lower for k in ("cost", "spend", "revenue", "gmv", "budget", "usd", "$"))

    if is_pct_ratio:
        # Values stored as 0–1 ratio (e.g. 0.166) → multiply to percentage
        if abs(f) <= 1.5:
            return f"{f * 100:.2f}%"
        # Already in percent form (e.g. 95.0)
        return f"{f:.2f}%"
    elif is_currency:
        if abs(f) >= 1_000_000:
            return f"${f / 1_000_000:.2f}M"
        elif abs(f) >= 1_000:
            return f"${f:,.0f}"
        return f"${f:.2f}"
    else:
        # General numeric: trim trailing zeros, add thousands separator if large
        if abs(f) >= 1_000:
            return f"{f:,.2f}".rstrip("0").rstrip(".")
        # Small decimals — show up to 4 sig figs
        if abs(f) < 0.01 and f != 0:
            return f"{f:.6f}".rstrip("0")
        return f"{f:.4f}".rstrip("0").rstrip(".")


def _mom_delta(current_raw: Optional[str], prev_raw: Optional[str], metric_name: str = "") -> Dict[str, Any]:
    """Compute MoM delta. Returns {value, positive} or empty if not computable."""
    if not current_raw or not prev_raw:
        return {}
    try:
        curr = float(current_raw.replace(",", "").replace("%", "").strip())
        prev = float(prev_raw.replace(",", "").replace("%", "").strip())
        delta = curr - prev
        if delta == 0:
            return {}
        name_lower = metric_name.lower()
        is_pct = any(k in name_lower for k in ("rate", "penetration", "coverage", "%", "pesr", "adoption", "compliant", "x-sell"))
        if is_pct:
            # delta is in percentage points
            formatted = f"{delta * 100:+.2f}pp MoM" if abs(delta) < 1 else f"{delta:+.2f}pp MoM"
        elif abs(delta) >= 1_000_000:
            formatted = f"{delta / 1_000_000:+.2f}M MoM"
        elif abs(delta) >= 1_000:
            formatted = f"{delta:+,.0f} MoM"
        else:
            formatted = f"{delta:+.2f}".rstrip("0").rstrip(".") + " MoM"
        return {"value": formatted, "positive": delta >= 0}
    except (ValueError, TypeError):
        return {}


def _build_tags(init) -> List[Dict[str, str]]:
    tags = []
    aop = (getattr(init, "aop_impact", None) or "").strip()
    if aop in ("AOP Critical", "AOP Relevant"):
        tags.append({"label": aop, "style": "aop"})
    if (getattr(init, "spillover", None) or "").strip().lower() in ("yes", "true", "spillover"):
        tags.append({"label": "Spillover", "style": "spill"})
    return tags


def _clean_metric_label(raw_name: str, initiative_name: str = "") -> str:
    """
    Produce a short display label for a metric name.

    Strips leading numbering (e.g. '1.', '2)', '1)') and the initiative name
    prefix if present, then truncates to 20 characters.
    """
    import re
    label = raw_name.strip()
    # Strip leading number prefix: "1.", "1)", "1. ", "2) " etc.
    label = re.sub(r"^\d+[\.\)]\s*", "", label)
    # Strip initiative name prefix (case-insensitive)
    if initiative_name:
        init_lower = initiative_name.strip().lower()
        if label.lower().startswith(init_lower):
            label = label[len(initiative_name):].strip().lstrip(":-–—").strip()
    # Final truncation
    if len(label) > 20:
        label = label[:20] + "…"
    return label or raw_name[:20]


def _format_initiative_for_newsletter(
    init,
    metrics: List,
    actuals_by_metric: Dict[int, List],
    period: str,
    prev_period: str,
) -> Dict[str, Any]:
    # Build per-metric display rows (up to 3)
    metric_rows = []
    for m in metrics[:3]:
        rows = actuals_by_metric.get(m.id, [])
        current_raw = _get_actual_for_period(rows, period)
        prev_raw = _get_actual_for_period(rows, prev_period)
        mom = _mom_delta(current_raw, prev_raw, m.metric_name)
        # Only show target/baseline if they look like a short numeric value (not a long description)
        def _is_short_numeric(val: Optional[str]) -> bool:
            if not val:
                return False
            stripped = val.strip()
            if len(stripped) > 30:
                return False
            try:
                float(stripped.replace(",", "").replace("%", "").replace("$", "").replace("M", "").strip())
                return True
            except (ValueError, TypeError):
                # Accept short strings like "NA", "TBD", "—" but not sentences
                return len(stripped) <= 10

        metric_rows.append({
            "label": _clean_metric_label(m.metric_name, init.initiative),
            "value": _format_metric_value(current_raw, m.metric_name),
            "target": _format_metric_value(m.target, m.metric_name) if _is_short_numeric(m.target) else None,
            "baseline": _format_metric_value(m.baseline, m.metric_name) if _is_short_numeric(m.baseline) else None,
            "mom": mom,
        })

    # Split impact_summary vs next_steps
    impact_summary = (init.impact_summary or "").strip()
    next_steps = None
    for marker in ("Next Steps:", "Next Step:", "NEXT STEPS:", "NEXT STEP:"):
        if marker in impact_summary:
            parts = impact_summary.split(marker, 1)
            impact_summary = parts[0].strip()
            next_steps = parts[1].strip()
            break

    return {
        "id": init.id,
        "name": init.initiative,
        "tf_lead": init.tf_lead or "",
        "pa": init.pa or "",
        "phase": init.initiative_phase or "",
        "spillover": (init.spillover or "").strip().lower() in ("yes", "true"),
        "health_status": init.impact_health_flag or "Not Launched",
        "tags": _build_tags(init),
        "metrics": metric_rows,
        "impact_summary": impact_summary,
        "next_steps": next_steps,
        "is_aop": (getattr(init, "aop_impact", None) or "") in ("AOP Critical", "AOP Relevant"),
    }


# ---------------------------------------------------------------------------
# Main data assembly
# ---------------------------------------------------------------------------

def build_newsletter_sections(cycle_id: int, period: str, db: Session) -> Dict[str, Any]:
    """
    Assemble all template variables from live TopX data.

    period: "YYYY-MM" — the reporting month being summarised.
    """
    repo = Top40Repository(db)

    cycle = repo.get_reporting_cycle(cycle_id)
    if cycle is None:
        raise ValueError(f"Reporting cycle {cycle_id} not found")

    initiatives = repo.get_all_initiatives(cycle_id)
    prev_period = _prev_period(period)

    # Bulk-fetch actuals for all initiatives
    initiative_ids = [i.id for i in initiatives]
    bulk_actuals = repo.get_monthly_actuals_bulk(initiative_ids, cycle_id)

    # Fetch metrics per initiative (grouped)
    from app.storage.models import Top40Metric
    metric_rows = (
        db.query(Top40Metric)
        .filter(Top40Metric.reporting_cycle_id == cycle_id)
        .order_by(Top40Metric.initiative_id, Top40Metric.display_order)
        .all()
    )
    metrics_by_init: Dict[int, List] = {}
    for m in metric_rows:
        metrics_by_init.setdefault(m.initiative_id, []).append(m)

    _not_launched_flags = {"℗ Not Launched", "Not Launched"}

    buckets: Dict[str, List] = {
        "on_track": [], "at_risk": [], "achieved": [],
        "impact_wip": [], "sunset": [],
    }

    for init in initiatives:
        tracking_state = (init.impact_tracking_state or "").strip()
        if tracking_state in ("Discontinued",):
            continue
        # Not Launched initiatives are excluded from the newsletter body
        if (init.impact_health_flag or "").strip() in _not_launched_flags and tracking_state not in ("Sunset",):
            continue

        metrics = metrics_by_init.get(init.id, [])
        actuals_by_metric = bulk_actuals.get(init.id, {})
        entry = _format_initiative_for_newsletter(
            init, metrics, actuals_by_metric, period, prev_period
        )

        if tracking_state == "Sunset":
            buckets["sunset"].append(entry)
        else:
            bucket_key = {
                "On Track": "on_track",
                "At Risk": "at_risk",
                "Achieved": "achieved",
                "Impact WIP": "impact_wip",
            }.get(init.impact_health_flag or "", "impact_wip")
            buckets[bucket_key].append(entry)

    total = len([i for i in initiatives if (i.impact_tracking_state or "") not in ("Discontinued",)])
    launched = sum(
        1 for i in initiatives
        if (i.impact_health_flag or "").strip() not in _not_launched_flags
        and (i.impact_tracking_state or "") not in ("Discontinued",)
    )
    on_track_count = len(buckets["on_track"])
    at_risk_count = len(buckets["at_risk"])
    wip_count = len(buckets["impact_wip"])

    frontend_url = getattr(app_config, "frontend_url", "https://omniagent.example.com")
    omniagent_link = f"{frontend_url}/topx-impact-scorecard"

    return {
        "cycle_name": cycle.name,
        "period": period,
        "period_label": _format_period_label(period),
        "data_date": _format_data_date(period),
        "portfolio_label": cycle.name,
        "stats": {
            "total": total,
            "launched": launched,
            "launched_pct": round(launched / total * 100) if total else 0,
            "on_track_count": on_track_count,
            "on_track_pct": round(on_track_count / total * 100) if total else 0,
            "at_risk_count": at_risk_count,
            "at_risk_pct": round(at_risk_count / total * 100) if total else 0,
            "wip_count": wip_count,
            "wip_pct": round(wip_count / total * 100) if total else 0,
        },
        "sections": buckets,
        "section_order": ["on_track", "at_risk", "impact_wip", "achieved", "sunset"],
        "review_calendar": repo.get_review_calendar_entries(cycle_id),
        "omniagent_link": omniagent_link,
        "announcement_text": "",  # overridden by DB value after first save
    }


# ---------------------------------------------------------------------------
# HTML render
# ---------------------------------------------------------------------------

def render_newsletter_html(sections_data: Dict[str, Any]) -> str:
    env = Environment(
        loader=FileSystemLoader(_TEMPLATES_DIR),
        autoescape=True,
    )
    template = env.get_template("newsletter.html")
    return template.render(**sections_data)


# ---------------------------------------------------------------------------
# PDF export
# ---------------------------------------------------------------------------

def render_newsletter_pdf(html_content: str) -> bytes:
    from weasyprint import HTML
    return HTML(string=html_content, base_url=_TEMPLATES_DIR).write_pdf()
