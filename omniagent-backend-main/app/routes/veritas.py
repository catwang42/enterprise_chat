"""
Veritas — validation run tracking API.

Stores per-user reconciliation run metrics when a user clicks "Run Validation"
in the Veritas browser-side tool.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.adk_agent import get_llm
from app.agents.config import LLMProvider
from app.routes.system_prompts import get_current_user_info
from app.storage.connection import get_session
from app.storage.models import VeritasValidationRun

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/veritas", tags=["veritas"])


# ─── Pydantic schemas ─────────────────────────────────────────────────────────


class ValidationRunSummary(BaseModel):
    total_rows_a: int = 0
    total_rows_b: int = 0
    matched_rows: int = 0
    variance_count: int = 0
    total_variance_amount: float = 0
    missing_in_a: int = 0
    missing_in_b: int = 0
    amount_mismatches: int = 0
    within_tolerance_count: int = 0


class TrackValidationRunRequest(BaseModel):
    report_name: str = ""
    source_a_file_name: str = ""
    source_b_file_name: str = ""
    source_a_row_count: int = 0
    source_b_row_count: int = 0
    source_a_file_size: int = 0
    source_b_file_size: int = 0
    column_mapping_count: int = 0
    tolerance: Optional[float] = None
    standardize_keys: bool = False
    standardize_dates: bool = False
    summary: ValidationRunSummary
    run_at: Optional[datetime] = None


class TrackValidationRunResponse(BaseModel):
    id: UUID
    user_id: str
    report_name: str
    run_at: datetime
    created_at: datetime


# ─── Endpoints ────────────────────────────────────────────────────────────────


@router.post("/runs", response_model=TrackValidationRunResponse)
async def track_validation_run(
    body: TrackValidationRunRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Record a completed Veritas validation run for the current user."""
    username, _ = user_info

    run = VeritasValidationRun(
        user_id=username,
        report_name=body.report_name,
        source_a_file_name=body.source_a_file_name,
        source_b_file_name=body.source_b_file_name,
        source_a_row_count=body.source_a_row_count,
        source_b_row_count=body.source_b_row_count,
        source_a_file_size=body.source_a_file_size,
        source_b_file_size=body.source_b_file_size,
        column_mapping_count=body.column_mapping_count,
        tolerance=body.tolerance,
        standardize_keys=body.standardize_keys,
        standardize_dates=body.standardize_dates,
        total_rows_a=body.summary.total_rows_a,
        total_rows_b=body.summary.total_rows_b,
        matched_rows=body.summary.matched_rows,
        variance_count=body.summary.variance_count,
        total_variance_amount=body.summary.total_variance_amount,
        missing_in_a=body.summary.missing_in_a,
        missing_in_b=body.summary.missing_in_b,
        amount_mismatches=body.summary.amount_mismatches,
        within_tolerance_count=body.summary.within_tolerance_count,
        run_at=body.run_at or datetime.utcnow(),
    )

    db.add(run)
    db.commit()
    db.refresh(run)

    logger.info(
        "Veritas run tracked: user=%s report=%r variances=%d",
        username,
        run.report_name,
        run.variance_count,
    )

    return TrackValidationRunResponse(
        id=run.id,
        user_id=run.user_id,
        report_name=run.report_name,
        run_at=run.run_at,
        created_at=run.created_at,
    )


# ─── AI Summary ───────────────────────────────────────────────────────────────


class TopGroup(BaseModel):
    name: str
    variance: float


class AiSummaryRequest(BaseModel):
    match_rate: float
    total_rows_a: int
    total_rows_b: int
    matched_rows: int
    variance_count: int
    total_variance_amount: float
    missing_in_a: int
    missing_in_b: int
    amount_mismatches: int
    within_tolerance_count: int
    top_variance: float
    top_groups: list[TopGroup] = []
    static_findings: list[str] = []
    static_actions: list[str] = []
    source_a_file_name: str = ""
    source_b_file_name: str = ""


class AiSummaryResponse(BaseModel):
    summary: str


def _build_prompt(body: AiSummaryRequest) -> str:
    groups_text = ""
    if body.top_groups:
        lines = [f"  - {g.name}: ${g.variance:,.2f}" for g in body.top_groups[:3]]
        groups_text = "Top variance groups:\n" + "\n".join(lines) + "\n"

    findings_text = ""
    if body.static_findings:
        lines = [f"  {i + 1}. {f}" for i, f in enumerate(body.static_findings)]
        findings_text = "Identified patterns:\n" + "\n".join(lines) + "\n"

    return (
        f"Reconciliation statistics:\n"
        f"  - Match rate: {body.match_rate:.1f}% "
        f"({body.matched_rows:,} of {body.matched_rows + body.variance_count:,} records matched)\n"
        f"  - Unresolved variances: {body.variance_count:,} rows "
        f"totaling ${body.total_variance_amount:,.2f}\n"
        f"  - Missing from {body.source_a_file_name or 'Source A'}: {body.missing_in_a:,}\n"
        f"  - Missing from {body.source_b_file_name or 'Source B'}: {body.missing_in_b:,}\n"
        f"  - Amount mismatches: {body.amount_mismatches:,}\n"
        f"  - Within tolerance: {body.within_tolerance_count:,}\n"
        f"  - Largest single variance: ${body.top_variance:,.2f}\n"
        f"{groups_text}"
        f"{findings_text}"
        f"\nWrite a 2–3 sentence executive summary for a business stakeholder. "
        f"Be specific with the key numbers, identify the primary concern, "
        f"and state one clear recommended next step. "
        f"Do not use bullet points or headers — write in plain prose."
    )


@router.post("/ai-summary", response_model=AiSummaryResponse)
async def generate_ai_summary(
    body: AiSummaryRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> AiSummaryResponse:
    """Generate an AI narrative summary for a Veritas reconciliation result.

    Only aggregated statistics are sent to the LLM — no raw file content or
    individual transaction records leave the user's device.
    """
    username, _ = user_info
    prompt = _build_prompt(body)

    try:
        llm = get_llm(
            provider=LLMProvider.ANTHROPIC,
            anthropic_model="aws/us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.3,
            max_tokens=200,
            timeout=30,
        )
        messages = [
            SystemMessage(content="You are a data reconciliation expert. Write concise, professional analysis in plain prose."),
            HumanMessage(content=prompt),
        ]
        result = await llm.ainvoke(messages)
        summary = result.content.strip()
    except Exception as exc:
        logger.exception("Unexpected error generating AI summary for user=%s", username)
        raise HTTPException(status_code=500, detail="Failed to generate summary. Please try again.") from exc

    logger.info("Veritas AI summary generated: user=%s match_rate=%.1f%%", username, body.match_rate)
    return AiSummaryResponse(summary=summary)
