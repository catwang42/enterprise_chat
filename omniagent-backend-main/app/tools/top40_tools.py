"""
TopX / Top40 LangChain tools for the Re-knew agent.

These tools give the Re-knew ReAct agent access to live TopX data and
curated Google Drive knowledge documents, so it can answer questions that
go beyond the dashboard context passed by the frontend.

All tools are synchronous and use a SessionLocal database connection.
"""

import json
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from langchain_core.tools import tool

logger = logging.getLogger(__name__)


def _json_default(obj):
    """JSON serializer for types not handled by the default encoder."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


# ---------------------------------------------------------------------------
# Helper: build a DB session safely
# ---------------------------------------------------------------------------

def _get_db_session():
    from app.storage.connection import SessionLocal
    return SessionLocal()


# ---------------------------------------------------------------------------
# Helper: resolve the active cycle_id
# ---------------------------------------------------------------------------

def _resolve_cycle_id(repo, cycle_id: Optional[int]) -> Optional[int]:
    if cycle_id is not None:
        return cycle_id
    cycle = repo.get_active_reporting_cycle()
    return cycle.id if cycle else None


# ===========================================================================
# TopX data tools
# ===========================================================================

@tool
def get_initiatives_summary(health_filter: str = "all") -> str:
    """
    Get a summary of all TopX initiatives for the active reporting cycle.

    Returns each initiative's name, TF Lead, PA, health status, impact summary,
    phase, AOP vertical, and AOP impact level.

    Args:
        health_filter: Filter by health status. One of: 'all', 'At Risk',
                       'On Track', 'Achieved', 'Not Launched', 'Impact WIP'.
                       Defaults to 'all'.

    Returns:
        JSON array of initiative summaries.
    """
    db = _get_db_session()
    try:
        from app.storage.top40_repository import Top40Repository
        repo = Top40Repository(db)

        cycle_id = _resolve_cycle_id(repo, None)
        if cycle_id is None:
            return json.dumps({"error": "No active reporting cycle found."}, default=_json_default)

        initiatives = repo.get_all_initiatives(cycle_id)

        results = []
        for init in initiatives:
            health = init.impact_health_flag or "Not Filled"
            if health_filter != "all" and health.lower() != health_filter.lower():
                continue
            results.append({
                "id": init.id,
                "initiative": init.initiative,
                "tf_lead": init.tf_lead,
                "pa": init.pa,
                "pm": init.pm,
                "phase": init.initiative_phase,
                "spillover": init.spillover,
                "health_status": health,
                "impact_summary": init.impact_summary,
                "aop_verticals": init.aop_verticals,
                "aop_impact": init.aop_impact,
                "aop_future_impact": init.aop_future_impact,
                "impact_tracking_state": init.impact_tracking_state,
            })

        return json.dumps({
            "cycle_id": cycle_id,
            "filter": health_filter,
            "count": len(results),
            "initiatives": results,
        }, default=_json_default)
    except Exception as e:
        logger.error(f"get_initiatives_summary error: {e}", exc_info=True)
        return json.dumps({"error": str(e)}, default=_json_default)
    finally:
        db.close()


@tool
def get_initiative_detail(initiative_name: str) -> str:
    """
    Get detailed information for a specific initiative by name (case-insensitive partial match).

    Returns metrics with baseline, target, actuals, monthly trend data, health flag,
    impact summary, AOP details, and contact information (TF Lead, PM, PA).

    Args:
        initiative_name: Full or partial name of the initiative to look up.

    Returns:
        JSON object with initiative details and its metrics.
    """
    db = _get_db_session()
    try:
        from app.storage.top40_repository import Top40Repository
        repo = Top40Repository(db)

        cycle_id = _resolve_cycle_id(repo, None)
        if cycle_id is None:
            return json.dumps({"error": "No active reporting cycle found."}, default=_json_default)

        initiatives = repo.get_all_initiatives(cycle_id)
        matched = [
            i for i in initiatives
            if initiative_name.lower() in (i.initiative or "").lower()
        ]

        if not matched:
            return json.dumps({"error": f"No initiative found matching '{initiative_name}'."}, default=_json_default)

        init = matched[0]
        metrics_data = []
        metrics = repo.get_metrics_for_initiative(init.id)
        for m in metrics:
            actuals = repo.get_monthly_actuals(init.id, m.id, cycle_id)
            actuals_list = [
                {"period": a.period, "actual_value": a.actual_value, "actual_formatted": a.actual_formatted}
                for a in actuals
            ]
            metrics_data.append({
                "metric_name": m.metric_name,
                "baseline": m.baseline,
                "target": m.target,
                "unit_type": m.unit_type,
                "has_midas_metric": m.has_midas_metric,
                "is_live": m.is_live,
                "target_revised_at": m.target_revised_at.isoformat() if m.target_revised_at else None,
                "original_target": m.original_target,
                "monthly_actuals": actuals_list,
            })

        return json.dumps({
            "initiative": init.initiative,
            "tf_lead": init.tf_lead,
            "pm": init.pm,
            "pa": init.pa,
            "phase": init.initiative_phase,
            "spillover": init.spillover,
            "health_status": init.impact_health_flag or "Not Filled",
            "impact_summary": init.impact_summary,
            "aop_verticals": init.aop_verticals,
            "aop_impact": init.aop_impact,
            "aop_future_impact": init.aop_future_impact,
            "impact_tracking_state": init.impact_tracking_state,
            "metrics": metrics_data,
        }, default=_json_default)
    except Exception as e:
        logger.error(f"get_initiative_detail error: {e}", exc_info=True)
        return json.dumps({"error": str(e)}, default=_json_default)
    finally:
        db.close()


@tool
def get_metrics_gap_analysis() -> str:
    """
    Get all TopX initiatives ranked by their gap to EOY (end-of-year) targets.

    Useful for identifying which initiatives have the largest shortfall relative
    to their targets.

    Returns:
        JSON array of initiatives sorted by largest absolute gap to EOY target,
        with current actuals and target values.
    """
    db = _get_db_session()
    try:
        from app.storage.top40_repository import Top40Repository
        repo = Top40Repository(db)

        cycle_id = _resolve_cycle_id(repo, None)
        if cycle_id is None:
            return json.dumps({"error": "No active reporting cycle found."}, default=_json_default)

        initiatives = repo.get_all_initiatives(cycle_id)
        gap_list = []

        for init in initiatives:
            metrics = repo.get_metrics_for_initiative(init.id)
            for m in metrics:
                actuals = repo.get_monthly_actuals(init.id, m.id, cycle_id)
                latest_actual = actuals[-1].actual_value if actuals else None
                try:
                    target_val = float(m.target.replace(",", "").replace("%", "")) if m.target else None
                except (ValueError, AttributeError):
                    target_val = None

                if latest_actual is not None and target_val is not None:
                    gap = target_val - latest_actual
                    gap_list.append({
                        "initiative": init.initiative,
                        "tf_lead": init.tf_lead,
                        "health_status": init.impact_health_flag or "Not Filled",
                        "metric_name": m.metric_name,
                        "unit_type": m.unit_type,
                        "latest_actual": latest_actual,
                        "target": target_val,
                        "gap_to_target": round(gap, 4),
                    })

        gap_list.sort(key=lambda x: abs(x["gap_to_target"]), reverse=True)
        return json.dumps({"cycle_id": cycle_id, "count": len(gap_list), "initiatives": gap_list}, default=_json_default)
    except Exception as e:
        logger.error(f"get_metrics_gap_analysis error: {e}", exc_info=True)
        return json.dumps({"error": str(e)}, default=_json_default)
    finally:
        db.close()


@tool
def get_aop_at_risk_initiatives() -> str:
    """
    Get all TopX initiatives that are at risk for their 2026 AOP impact commitment.

    Returns initiatives where the AOP impact is flagged as 'At Risk' or where
    health_status is 'At Risk' and the initiative has an AOP commitment.

    Returns:
        JSON array with initiative name, AOP vertical, AOP impact level,
        current health status, and TF Lead.
    """
    db = _get_db_session()
    try:
        from app.storage.top40_repository import Top40Repository
        repo = Top40Repository(db)

        cycle_id = _resolve_cycle_id(repo, None)
        if cycle_id is None:
            return json.dumps({"error": "No active reporting cycle found."}, default=_json_default)

        initiatives = repo.get_all_initiatives(cycle_id)
        at_risk = []
        for init in initiatives:
            health = init.impact_health_flag or "Not Filled"
            has_aop = bool(init.aop_verticals) or init.aop_impact or init.aop_future_impact
            is_at_risk = (
                health == "At Risk"
                or str(init.aop_impact).lower() in ("at_risk", "at risk")
                or str(init.aop_future_impact).lower() in ("at_risk", "at risk")
            )
            if has_aop and is_at_risk:
                at_risk.append({
                    "initiative": init.initiative,
                    "tf_lead": init.tf_lead,
                    "health_status": health,
                    "aop_verticals": init.aop_verticals,
                    "aop_impact": init.aop_impact,
                    "aop_future_impact": init.aop_future_impact,
                    "impact_tracking_state": init.impact_tracking_state,
                })

        return json.dumps({"cycle_id": cycle_id, "count": len(at_risk), "at_risk_initiatives": at_risk}, default=_json_default)
    except Exception as e:
        logger.error(f"get_aop_at_risk_initiatives error: {e}", exc_info=True)
        return json.dumps({"error": str(e)}, default=_json_default)
    finally:
        db.close()


@tool
def get_unlaunched_initiatives_with_timeline() -> str:
    """
    Get all TopX initiatives with 'Not Launched' health status.

    Returns initiative name, TF Lead, phase, and spillover flag which indicates
    if the initiative carried over from a previous cycle.

    Returns:
        JSON array of not-launched initiatives.
    """
    db = _get_db_session()
    try:
        from app.storage.top40_repository import Top40Repository
        repo = Top40Repository(db)

        cycle_id = _resolve_cycle_id(repo, None)
        if cycle_id is None:
            return json.dumps({"error": "No active reporting cycle found."}, default=_json_default)

        initiatives = repo.get_all_initiatives(cycle_id)
        unlaunched = [
            {
                "initiative": init.initiative,
                "tf_lead": init.tf_lead,
                "pa": init.pa,
                "phase": init.initiative_phase,
                "spillover": init.spillover,
                "aop_verticals": init.aop_verticals,
                "impact_tracking_state": init.impact_tracking_state,
            }
            for init in initiatives
            if (init.impact_health_flag or "").lower() in ("not launched", "not_launched")
        ]

        return json.dumps({"cycle_id": cycle_id, "count": len(unlaunched), "unlaunched_initiatives": unlaunched}, default=_json_default)
    except Exception as e:
        logger.error(f"get_unlaunched_initiatives_with_timeline error: {e}", exc_info=True)
        return json.dumps({"error": str(e)}, default=_json_default)
    finally:
        db.close()


@tool
def get_reporting_cycle_info() -> str:
    """
    Get metadata for the active reporting cycle.

    Returns the cycle name, current period, refresh day, deadline day,
    start month, end month, and baseline information.

    Returns:
        JSON object with active cycle metadata.
    """
    db = _get_db_session()
    try:
        from app.storage.top40_repository import Top40Repository
        repo = Top40Repository(db)

        cycle = repo.get_active_reporting_cycle()
        if cycle is None:
            return json.dumps({"error": "No active reporting cycle found."}, default=_json_default)

        return json.dumps({
            "id": cycle.id,
            "name": cycle.name,
            "half": cycle.half,
            "year": cycle.year,
            "current_period": cycle.current_period,
            "start_month": cycle.start_month,
            "end_month": cycle.end_month,
            "baseline_month": cycle.baseline_month,
            "baseline_label": cycle.baseline_label,
            "target_label": cycle.target_label,
        }, default=_json_default)
    except Exception as e:
        logger.error(f"get_reporting_cycle_info error: {e}", exc_info=True)
        return json.dumps({"error": str(e)}, default=_json_default)
    finally:
        db.close()


# ===========================================================================
# Knowledge document tool
# ===========================================================================

@tool
def query_knowledge_documents(topic: str) -> str:
    """
    Search curated TopX knowledge documents for context on a given topic.

    Documents include: WEF Agenda, WEF Tracker, Rollout Plan, OmniAgent Impact
    Score Card guidelines, and any other documents registered by admins.

    Use this tool for questions about:
    - Why targets were revised (check WEF Agenda)
    - PIC / owner assignments (check rollout tracker)
    - How to update the Impact Summary (check guidelines)
    - Rollout timelines and launch schedules (check rollout tracker)
    - Process and how-to questions (check guidelines)
    - Real-time rollout status and EnterpriseX dashboard links (check guidelines)

    Args:
        topic: The topic or question to search for in the documents.

    Returns:
        Relevant text from knowledge documents, with source labels and
        last-fetched timestamps so the user can judge freshness.
    """
    db = _get_db_session()
    try:
        from app.storage.top40_repository import TopXKnowledgeDocRepository
        repo = TopXKnowledgeDocRepository(db)

        docs = repo.get_active()
        if not docs:
            return (
                "No knowledge documents are currently available. "
                "An admin can register Google Drive documents via the Re-knew Configuration panel."
            )

        sections = []
        for doc in docs:
            fetched_str = (
                doc.last_fetched_at.strftime("%Y-%m-%d %H:%M UTC")
                if doc.last_fetched_at else "never"
            )
            header = f"### {doc.drive_file_name or doc.drive_file_id} (last updated: {fetched_str})"
            sections.append(f"{header}\n\n{doc.extracted_text}")

        return "\n\n---\n\n".join(sections)
    except Exception as e:
        logger.error(f"query_knowledge_documents error: {e}", exc_info=True)
        return json.dumps({"error": str(e)}, default=_json_default)
    finally:
        db.close()


# Convenience list for registering all Re-knew tools in one place
REKNEW_TOOLS = [
    get_initiatives_summary,
    get_initiative_detail,
    get_metrics_gap_analysis,
    get_aop_at_risk_initiatives,
    get_unlaunched_initiatives_with_timeline,
    get_reporting_cycle_info,
    query_knowledge_documents,
]
