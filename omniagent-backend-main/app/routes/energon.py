"""
Energon API Routes

Endpoints for Energon shareable report links.
"""

import logging
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.routes.system_prompts import get_current_user_info
from app.storage.connection import get_session
from app.storage.energon_report_repository import EnergonReportRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/marketing-ai/energon", tags=["Energon"])

_STUCK_THRESHOLD_MINUTES = 10

# Total expected generation time in seconds (used for fallback estimates).
_TOTAL_EXPECTED_SECONDS = 130


def _compute_inprogress_payload(
    report,
    elapsed_seconds: float,
    content_item_count: int = 0,
    ai_variants_enabled: bool = False,
) -> dict[str, Any]:
    """Build the operations list and progress from actual stage completion log or elapsed time estimate."""
    import json

    stage_log = report.stage_completion_log or {}
    start_time = report.report_generation_start_timestamp_utc

    # Stage definitions with dynamic details
    stages = [
        ("data_collection", "Connected to data sources", 
         f"{content_item_count} unique content loaded" if content_item_count > 0 
         else "Retrieving content performance history"),
        ("amplify", "Analyzed amplify opportunities", "Identifying scale-up content"),
        ("continue", "Analyzed continue formulas", "Extracting winning patterns"),
        ("boost", "Analyzed boost combos", "Finding value propositions"),
        ("deprioritise", "Analyzed anti-patterns", "Benchmarking and categorising content into quadrants"),
        ("synthesis", "Synthesized recommendations", "Generating insights"),
    ]
    
    # Add AI content generation stage if enabled
    if ai_variants_enabled:
        stages.append(("ai_content", "Generated AI content", "Putting the final touches"))

    operations: list[dict[str, Any]] = []
    progress_sum = 0
    base_stage_weight = 100 / len(stages)

    for stage_id, title, detail in stages:
        if stage_id in stage_log:
            # Actual completion recorded
            completion_data = stage_log[stage_id]
            completed_at_str = completion_data.get("completed_at_utc")
            duration = completion_data.get("duration_seconds", 0)
            timestamp_str = None
            try:
                from datetime import datetime
                completed_at = datetime.fromisoformat(completed_at_str)
                timestamp_str = completed_at.strftime("%H:%M:%S")
            except (ValueError, TypeError, AttributeError):
                pass
            operations.append({
                "id": stage_id,
                "title": title,
                "detail": detail,
                "status": "done",
                "timestamp": timestamp_str,
            })
            progress_sum += base_stage_weight
        else:
            # Use estimate if not completed yet
            operations.append({
                "id": stage_id,
                "title": title,
                "detail": detail,
                "status": "pending",
                "timestamp": None,
            })

    # If some stages completed, current stage is 'active'
    if operations and progress_sum < 100:
        # Mark the first pending stage as active
        for op in operations:
            if op["status"] == "pending":
                op["status"] = "active"
                progress_sum += base_stage_weight * 0.5
                break

    overall_progress = min(99, int(progress_sum))
    remaining_seconds = None
    if overall_progress < 99:
        # Estimate remaining time based on how many stages are left
        remaining_pct = 99 - overall_progress
        remaining_seconds = max(5, int(remaining_pct / 100 * 180))

    return {
        "overall_progress_percent": overall_progress,
        "estimated_remaining_seconds": remaining_seconds,
        "operations": operations,
    }


@router.get("/shared/{energon_report_id}")
async def get_shared_energon_report(
    energon_report_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """
    Retrieve a shared Energon report by its report ID.

    Returns:
    - 404 if the row does not exist at all
    - { status: "in_progress", operations[], overall_progress_percent, estimated_remaining_seconds }
      if still generating (or stuck > 10 min → "failed")
    - { status: "failed", failure_detail, report_metadata, failed_at_timestamp } if generation failed
    - { status: "cancelled", ... } if cancelled
    - Full report_data dict if complete
    """
    username, _ = user_info
    repo = EnergonReportRepository(db)

    report = repo.get_by_id(energon_report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    report_metadata = {
        "country": report.country,
        "vertical": report.vertical,
        "product_offering": report.product_offering,
    }

    if report.report_generation_status == "cancelled":
        failed_at = None
        if report.report_generation_end_timestamp_utc:
            failed_at = report.report_generation_end_timestamp_utc.strftime("%H:%M:%S")
        return {
            "success": False,
            "status": "cancelled",
            "energon_report_id": energon_report_id,
            "report_metadata": report_metadata,
            "failed_at_timestamp": failed_at,
        }

    if report.report_generation_status == "failure":
        failed_at = None
        if report.report_generation_end_timestamp_utc:
            failed_at = report.report_generation_end_timestamp_utc.strftime("%H:%M:%S")

        failure_detail = report.failure_detail or {
            "code": "UNKNOWN_ERROR",
            "title": "Generation Failed",
            "detail": "An unexpected error occurred during report generation.",
            "causes": [],
        }
        return {
            "success": False,
            "status": "failed",
            "energon_report_id": energon_report_id,
            "failure_detail": failure_detail,
            "report_metadata": report_metadata,
            "failed_at_timestamp": failed_at,
        }

    if report.report_generation_status is None:
        elapsed = datetime.utcnow() - report.report_generation_start_timestamp_utc
        elapsed_seconds = elapsed.total_seconds()

        if elapsed > timedelta(minutes=_STUCK_THRESHOLD_MINUTES):
            return {
                "success": False,
                "status": "failed",
                "energon_report_id": energon_report_id,
                "detail": "Report generation timed out",
                "failure_detail": {
                    "code": "QUERY_TIMEOUT",
                    "title": "Generation Timed Out",
                    "detail": "The report took too long to generate.",
                    "causes": [
                        "Backend processing exceeded the maximum allowed time",
                        "Try again in a few minutes",
                    ],
                },
                "report_metadata": report_metadata,
                "failed_at_timestamp": datetime.utcnow().strftime("%H:%M:%S"),
            }

        progress_payload = _compute_inprogress_payload(
            report,
            elapsed_seconds,
            content_item_count=0,  # Will be extracted from report_data if available
            ai_variants_enabled=True,  # Default to True; can be config-driven
        )
        return {
            "success": True,
            "status": "in_progress",
            "energon_report_id": energon_report_id,
            **progress_payload,
        }

    # status == "success"
    repo.record_viewer(energon_report_id, viewer_user_id=username)
    return report.report_data or {}


@router.post("/shared/{energon_report_id}/cancel")
async def cancel_energon_report(
    energon_report_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """
    Cancel an in-progress Energon report generation.

    Marks the DB row as 'cancelled' so the backend pipeline stops at the next
    checkpoint. Safe to call multiple times (no-op if already terminal).
    Returns 404 if the row does not exist.
    """
    username, _ = user_info
    repo = EnergonReportRepository(db)

    report = repo.get_by_id(energon_report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    cancelled = repo.cancel_report(energon_report_id)
    logger.info(
        "⚡ [Marketing AI - Energon] cancel requested by user=%s report_id=%s newly_cancelled=%s",
        username,
        energon_report_id,
        cancelled,
    )
    return {
        "success": True,
        "cancelled": cancelled,
        "energon_report_id": energon_report_id,
    }
