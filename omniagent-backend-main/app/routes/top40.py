"""
Top40 Impact Scorecard Routes

Provides API endpoints for managing Top40 initiatives with Midas metrics integration,
multi-cycle reporting, period-based actuals, and point-in-time snapshots.
"""

import csv
import io
import json
import logging
import re
from datetime import datetime
from typing import Annotated, Any, Dict, List, Literal, Optional, Union

from fastapi import APIRouter, Depends, File, HTTPException, Header, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import AliasChoices, BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.config.permissions import GLOBAL_ADMIN_GROUPS, is_tile_admin
from app.apps.non_chat.top40 import (
    Top40Service,
    compute_cycle_periods,
    compute_last_complete_period,
    format_initiative,
    format_metric_value,
    format_reporting_cycle,
    format_updated_at,
)
from app.apps.non_chat.top40.audit_config import DB_TO_FRONTEND_FIELD_MAP, FRONTEND_TO_DB_FIELD_MAP
from app.apps.non_chat.top40.audit_service import log_field_change
from app.apps.non_chat.top40.service import parse_midas_dimensions
from app.apps.non_chat.top40.slack_service import TopXSlackService
from app.routes.system_prompts import get_current_user_info
from app.storage.connection import get_session
from app.storage.top40_repository import Top40Repository, upsert_page_visit

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/top40", tags=["top40"])


# ==================== Pydantic Models ====================

class MetricDetail(BaseModel):
    """Metric details for frontend consumption"""
    metricId: int
    name: str
    baseline: Optional[str] = None
    target: Optional[str] = None
    midasMetricUrl: Optional[str] = None
    unitType: Optional[str] = None
    aggregationType: Optional[str] = None
    hasMidasMetric: bool = True
    isLive: bool = False
    lastUpdated: Optional[str] = None
    monthlyActuals: List[Dict[str, Any]] = []
    # Deprecated — kept during frontend transition
    expectedJan26: Optional[str] = None
    actualsJan26: Optional[str] = None
    originalBaseline: Optional[str] = None
    originalTarget: Optional[str] = None
    baselineRevisedAt: Optional[str] = None
    targetRevisedAt: Optional[str] = None


class InitiativeResponse(BaseModel):
    """Initiative response model"""
    id: int
    initiative: str
    tfLead: Optional[str] = None
    spillover: Optional[str] = None
    initiativePhase: Optional[str] = None
    pm: Optional[str] = None
    pa: Optional[str] = None
    successMetrics: List[MetricDetail]
    impactHealthFlag: Optional[str] = None
    impactSummary: Optional[str] = None


class MidasMetricRequest(BaseModel):
    """Request for a single Midas metric (internal pipeline model)."""

    metricUrl: str
    periods: List[str]  # e.g., ["2025-12", "2026-01"]
    # ── Path B (legacy single-URL): pass extra grouping keys + Midas WHERE clause ──
    dimensions: List[str] = []
    filters: Optional[Dict] = None
    # ── Path A (v2 multi-dimension): ordered dimension items + AND-filter conditions ──
    # When path_a_items is non-empty the refresh job iterates over each item, makes
    # one Midas call per item, and assembles a multi-line actual_formatted result.
    path_a_items: List[Dict] = []                          # [{"key": str, "displayOrder": int}]
    path_a_filters: Dict[str, Union[str, List[str]]] = {}  # {"vertical": "EnterpriseMart"} or {"user_type": ["PAX","DAX"]}
    path_a_unit_type: Optional[str] = None                 # metric unit_type for formatting Path A values


class MidasBatchRequest(BaseModel):
    """Batch request for multiple Midas metrics."""
    metrics: List[MidasMetricRequest]


class ReminderConfig(BaseModel):
    """Reminder configuration flags."""
    days7: bool = Field(alias="days7")
    days3: bool = Field(alias="days3")
    days1: bool = Field(alias="days1")
    dayOf: bool = Field(alias="dayOf")

    class Config:
        populate_by_name = True


class NotificationConfigResponse(BaseModel):
    """Response model for notification configuration."""
    id: int
    monthlyRefreshDay: int
    deadlineDay: int
    reminders: ReminderConfig
    slackEnabled: Optional[bool] = False
    slackAdminChannelId: Optional[str] = None
    slackReminderChannelId: Optional[str] = None
    updatedAt: Optional[str] = None
    updatedBy: Optional[str] = None


class NotificationConfigUpdate(BaseModel):
    """Request model for updating notification configuration."""
    monthlyRefreshDay: int = Field(ge=1, le=28, description="Day of month when data clears and entry window opens (1-28)")
    deadlineDay: int = Field(ge=1, le=28, description="Day of month for deadline (1-28)")
    reminders: ReminderConfig
    slackEnabled: Optional[bool] = None
    slackAdminChannelId: Optional[str] = None
    slackReminderChannelId: Optional[str] = None


class NotificationTemplate(BaseModel):
    """Response model for notification template."""
    templateType: str = Field(description="Template type identifier")
    templateContent: str = Field(description="Template content with {variable} placeholders")
    availableVariables: list[str] = Field(description="List of available variables for this template")
    description: str = Field(description="Human-readable description of template purpose")


class NotificationTemplatesResponse(BaseModel):
    """Response model for all notification templates."""
    templates: list[NotificationTemplate]


class UpdateTemplateRequest(BaseModel):
    """Request model for updating a single template."""
    templateType: str = Field(description="Template type to update")
    templateContent: str = Field(description="New template content")


class UpdateTemplateContentRequest(BaseModel):
    """Request body for PUT /admin/notification-templates/{template_type} (path-param variant)."""
    templateContent: str = Field(description="New template content")


class DeadlineStatusResponse(BaseModel):
    """Response model for deadline status calculation."""
    deadlineDay: int
    currentDay: int
    status: str  # "on_track", "approaching", or "overdue"
    daysUntilDeadline: int
    nextDeadlineDate: str
    isApproaching: bool
    isOverdue: bool


class DataCycleConfigResponse(BaseModel):
    """Response model for data cycle configuration (simplified 2-field design)."""
    id: int
    monthlyRefreshDay: int
    deadlineDay: int
    updatedAt: Optional[str] = None
    updatedBy: Optional[str] = None


class DataCycleConfigUpdate(BaseModel):
    """Request model for updating data cycle configuration (simplified 2-field design)."""
    monthlyRefreshDay: int = Field(ge=1, le=28, description="Day of month when data clears and entry window opens (1-28)")
    deadlineDay: int = Field(ge=1, le=28, description="Reporting deadline day (1-28)")


class CycleStageResponse(BaseModel):
    """Response model for current cycle stage calculation (simplified)."""
    currentDay: int
    monthlyRefreshDay: int
    deadlineDay: int
    stage: str  # "sustain", "clearing", "entry_window", "approaching_deadline", "post_deadline"
    stageLabel: str
    description: str
    daysUntilDeadline: int
    isOverdue: bool


_ALLOWED_AOP_VERTICALS = {"ACE", "Ads", "Ecomm/Mart", "Express", "GFin", "Mobility", "Others"}

# LDAP Groups for Top40 permissions
TOP40_ADMIN_GROUP = "ti-plf-analytics-portal-topx-impact-score-card-admin"
TOP40_OWNER_GROUP = "ti-plf-analytics-portal-topx-impact-score-card-initiative-owners"
TOP40_USER_GROUP = "ti-plf-analytics-portal-topx-impact-score-card-user"

# Fields that initiative owners can edit
OWNER_ALLOWED_INITIATIVE_FIELDS = {"impact_health_flag", "impact_summary"}
OWNER_ALLOWED_METRIC_FIELDS = {
    "midas_metric_url",
    "midas_dimensions",
    # Owners can update actuals on metrics with no Midas source.
    # The has_midas_source guard in the PATCH handler blocks overwriting
    # Midas-sourced actuals regardless of this allowlist.
    "actual_value",
    "actual_formatted",
    "dimension_actuals",
    "source",
    "period",
}


def check_initiative_update_permission(
    groups: list[str], fields_being_updated: set[str]
) -> None:
    """
    Check if user has permission to update the specified initiative fields.

    Args:
        groups: List of LDAP groups the user belongs to
        fields_being_updated: Set of database field names being updated

    Raises:
        HTTPException: If user doesn't have permission
    """
    # Check for superadmin or Top40-specific admin
    is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
    is_admin = TOP40_ADMIN_GROUP in groups
    is_owner = TOP40_OWNER_GROUP in groups

    # Superadmins and admins can update any field
    if is_superadmin or is_admin:
        return

    # Initiative owners can only update specific fields
    if is_owner:
        if fields_being_updated.issubset(OWNER_ALLOWED_INITIATIVE_FIELDS):
            return  # Allowed

        # Owner trying to update restricted fields
        disallowed_fields = fields_being_updated - OWNER_ALLOWED_INITIATIVE_FIELDS
        raise HTTPException(
            status_code=403,
            detail=f"Initiative owners cannot update these fields: {', '.join(sorted(disallowed_fields))}. "
                   f"Allowed fields: {', '.join(sorted(OWNER_ALLOWED_INITIATIVE_FIELDS))}",
        )

    # User has neither admin nor owner permissions
    raise HTTPException(
        status_code=403,
        detail="You do not have permission to update initiatives. "
               "Required: admin or initiative owner role.",
    )


def check_metric_update_permission(
    groups: list[str], fields_being_updated: set[str]
) -> None:
    """
    Check if user has permission to update the specified metric fields.

    Args:
        groups: List of LDAP groups the user belongs to
        fields_being_updated: Set of database field names being updated

    Raises:
        HTTPException: If user doesn't have permission
    """
    # Check for superadmin or Top40-specific admin
    is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
    is_admin = TOP40_ADMIN_GROUP in groups
    is_owner = TOP40_OWNER_GROUP in groups

    # Superadmins and admins can update any field
    if is_superadmin or is_admin:
        return

    # Initiative owners can only update midas_metric_url
    if is_owner:
        if fields_being_updated.issubset(OWNER_ALLOWED_METRIC_FIELDS):
            return  # Allowed

        disallowed_fields = fields_being_updated - OWNER_ALLOWED_METRIC_FIELDS
        raise HTTPException(
            status_code=403,
            detail=f"Initiative owners cannot update these fields: {', '.join(sorted(disallowed_fields))}. "
                   f"Allowed fields: {', '.join(sorted(OWNER_ALLOWED_METRIC_FIELDS))}",
        )

    raise HTTPException(
        status_code=403,
        detail="You do not have permission to update metrics. "
               "Required: admin or initiative owner role.",
    )


def validate_https_url(url: str) -> bool:
    """
    Validate URL is HTTPS and reasonable length.

    Args:
        url: URL to validate

    Returns:
        True if valid, False otherwise
    """
    if not url:
        return False
    if not url.startswith("https://"):
        return False
    if len(url) > 2048:
        return False
    return True


def can_edit_midas_urls(
    groups: list[str],
    allow_multiple_midas_urls: bool,
) -> bool:
    """
    Check if user can edit Midas URLs for this metric.

    Args:
        groups: User's LDAP groups
        allow_multiple_midas_urls: Current state of feature flag

    Returns:
        True if user has permission, False otherwise
    """
    is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
    is_admin = TOP40_ADMIN_GROUP in groups
    is_owner = TOP40_OWNER_GROUP in groups

    # Admins can always edit
    if is_superadmin or is_admin:
        return True

    # Initiative owners can edit only when multiple URLs are enabled
    if allow_multiple_midas_urls and is_owner:
        return True

    return False


def can_manage_midas_config(groups: list[str]) -> bool:
    """
    Check if user can manage (enable/disable) Midas configuration.

    Args:
        groups: User's LDAP groups

    Returns:
        True if user is admin, False otherwise
    """
    is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
    is_admin = TOP40_ADMIN_GROUP in groups
    return is_superadmin or is_admin


class MidasDimensionItem(BaseModel):
    """A single dimension grouping key in the v2 midas_dimensions config."""
    key: str
    displayOrder: int = 0


class UpdateInitiativeRequest(BaseModel):
    """Request to update initiative fields.

    Null values for impactHealthFlag and impactSummary are supported
    to enable the monthly reset (Feature 4).
    """
    initiative: Optional[str] = None
    tfLead: Annotated[Optional[str], Field(validation_alias=AliasChoices("tfLead", "tf_lead"))] = None
    spillover: Optional[str] = None
    initiativePhase: Annotated[Optional[str], Field(validation_alias=AliasChoices("initiativePhase", "initiative_phase"))] = None
    pm: Optional[str] = None
    pa: Optional[str] = None
    paEmail: Annotated[Optional[str], Field(validation_alias=AliasChoices("paEmail", "pa_email"))] = None
    impactHealthFlag: Annotated[Optional[str], Field(validation_alias=AliasChoices("impactHealthFlag", "impact_health_flag"))] = None
    impactSummary: Annotated[Optional[str], Field(validation_alias=AliasChoices("impactSummary", "impact_summary"))] = None
    # Feature 2 — AOP flags (snake_case matches the frontend API contract directly)
    is_aop_initiative: Optional[bool] = None
    aop_verticals: Optional[List[str]] = None
    # Multi-year AOP and lifecycle tracking
    is_aop_future: Optional[bool] = None
    impact_tracking_state: Optional[Literal['Active', 'Discontinued', 'Hold']] = None
    # AOP tri-state enum (migration 073)
    aop_impact: Optional[Literal['AOP Critical', 'AOP Relevant', 'No AOP Impact']] = None
    aop_future_impact: Optional[Literal['AOP Critical', 'AOP Relevant', 'No AOP Impact']] = None
    garnet_impact: Optional[Literal['Protect', 'Stretch']] = None


class SaveDimensionsRequest(BaseModel):
    """V2 request to replace midas_dimensions on a metric.

    ``dimensions`` is the ordered list of Midas grouping keys.  An empty list
    clears the field (falls back to single-URL Path B).

    ``dimensionFilters`` are AND conditions applied to every Midas call.
    Values follow the v2 filter semantics:

    * **string** → equality filter: ``{"vertical": "EnterpriseMart"}``
    * **list of strings** → IN filter: ``{"user_type": ["PAX", "DAX"]}``
    """
    dimensions: List[MidasDimensionItem]
    dimensionFilters: Dict[str, Union[str, List[str]]] = {}


class UpdateMetricRequest(BaseModel):
    """Request to update a metric's fields (extended for multi-cycle support)."""
    name: Annotated[Optional[str], Field(validation_alias=AliasChoices("name", "metric_name"))] = None
    baseline: Optional[str] = None
    target: Optional[str] = None
    midasMetricUrl: Annotated[Optional[str], Field(validation_alias=AliasChoices("midasMetricUrl", "midas_metric_url"))] = None
    # Multi-period upsert fields
    period: Optional[str] = None          # 'YYYY-MM'; defaults to last_complete_period if omitted
    expectedValue: Optional[float] = None
    actualValue: Optional[float] = None
    # Free-text override for metrics whose display can't be expressed as a single float
    # (e.g. "ADR: 23.5%\niOS: 21.1%").  When provided, actual_value is stored as NULL
    # and actual_formatted is stored verbatim.  Mutually exclusive with actualValue.
    actualFormatted: Annotated[Optional[str], Field(validation_alias=AliasChoices("actualFormatted", "actual_formatted"))] = None
    # Parsed dimension breakdown for multi-dim actualFormatted values (e.g. "Android: 20.9%\niOS: 17.6%").
    # Each entry: {label: str, raw_value: float, formatted: str}.
    # Absent (None) means plain text — backend will write NULL to clear any stale Midas dimension data.
    dimensionActuals: Annotated[Optional[List[Dict[str, Any]]], Field(validation_alias=AliasChoices("dimensionActuals", "dimension_actuals"))] = None
    # Feature 3: explicit source field; when "manual" extra guard rails apply
    source: Optional[str] = None
    aggregationType: Annotated[Optional[str], Field(validation_alias=AliasChoices("aggregationType", "aggregation_type"))] = None
    hasMidasMetric: Annotated[Optional[bool], Field(validation_alias=AliasChoices("hasMidasMetric", "has_midas_metric"))] = None
    unitType: Annotated[Optional[str], Field(validation_alias=AliasChoices("unitType", "unit_type"))] = None
    # Deprecated — still accepted during transition
    expectedJan26: Annotated[Optional[str], Field(validation_alias=AliasChoices("expectedJan26", "expected_jan26", "expected_jan_26"))] = None


class ManualRefreshRequest(BaseModel):
    """Request for manual Midas refresh"""
    metricUrls: Optional[List[str]] = None  # None → refresh all


class ReportingCycleCreateRequest(BaseModel):
    """Request to create a new reporting cycle."""
    name: str
    half: str
    year: int
    startMonth: str
    endMonth: str
    baselineMonth: str
    baselineLabel: str
    targetLabel: str
    currentPeriod: str


class ReportingCyclePatchRequest(BaseModel):
    """Request to update a reporting cycle (all fields optional)."""
    baselineLabel: Optional[str] = None
    targetLabel: Optional[str] = None
    currentPeriod: Optional[str] = None
    isActive: Optional[bool] = None


class SnapshotCreateRequest(BaseModel):
    """Request to manually trigger a snapshot."""
    cycleId: Optional[int] = None  # defaults to active cycle

    # Frontend may send these, but backend ignores them (sets internally)
    snapshotType: Optional[str] = None  # ignored - always "manual"
    takenBy: Optional[str] = None  # ignored - extracted from auth

    class Config:
        # Allow extra fields from frontend without validation errors
        extra = "allow"


class SendRemindersRequest(BaseModel):
    """Request body for batch Slack reminders"""
    initiativeIds: List[int] = Field(..., alias="initiative_ids")  # Required - selected from frontend
    cycleId: int = Field(..., alias="cycle_id")  # Required - current cycle
    channel: Optional[str] = None  # Optional - override config channel

    class Config:
        populate_by_name = True


class SendSnapshotNotificationRequest(BaseModel):
    """Request body for snapshot notification"""
    cycleId: int
    snapshotId: int

    class Config:
        populate_by_name = True


# ==================== Multiple Midas URLs Models ====================

class UpdateMidasUrlsRequest(BaseModel):
    """Request to update Midas URLs for a metric."""
    primaryUrl: str
    secondaryUrl: Optional[str] = None
    allowMultipleMidasUrls: Optional[bool] = None


class UpdateMidasDimensionsPerUrlRequest(BaseModel):
    """Request to update dimensions for a specific URL."""
    urlType: Literal["primary", "secondary"]
    dimensions: List[MidasDimensionItem]
    dimensionFilters: Dict[str, Union[str, List[str]]] = {}


class UpdateMidasConfigRequest(BaseModel):
    """Request to enable/disable multiple Midas URLs for an initiative."""
    allowMultipleMidasUrls: bool


class UpdateMidasUrlsResponse(BaseModel):
    """Response when updating Midas URLs."""
    id: int
    name: str
    midasMetricUrl: str
    midasSecondaryUrl: Optional[str] = None
    allowMultipleMidasUrls: bool
    hasMidasMetric: bool
    updatedAt: str


# ==================== Health Check Endpoints ====================

@router.get("/health")
async def top40_health_check():
    """
    Health check endpoint for Top40 service connectivity testing.

    This endpoint requires no authentication and can be used by the frontend
    to verify that the backend is reachable before making authenticated requests.

    Returns:
        Simple status response with timestamp
    """
    return {
        "status": "healthy",
        "service": "top40",
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


# ==================== Page Visit Tracking ====================

@router.post("/page-visit", status_code=204)
async def record_page_visit(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Record a page visit for the TopX Impact Scorecard.

    Aggregated at day level per user with a 30-minute debounce:
    - First visit of the day creates a new row.
    - Re-entry after >30 min increments visit_count and updates last_visited_at.
    - Quick refresh within 30 min is silently ignored.

    Always returns 204 — tracking failures are logged but never surfaced to the UI.
    """
    user_id, _ = user_info
    try:
        upsert_page_visit(session, user_id)
    except Exception as e:
        logger.error(f"[top40] Failed to record page visit for {user_id}: {e}")


# ==================== Reporting Cycle Endpoints ====================

@router.get("/reporting-cycles/active")
async def get_active_reporting_cycle(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Return the currently active reporting cycle.

    Used by the frontend to drive column headers and Midas period ranges.
    Computes ``lastCompletePeriod`` (= currentPeriod minus one month) server-side.
    """
    try:
        repo = Top40Repository(session)
        cycle = repo.get_active_reporting_cycle()
        if not cycle:
            raise HTTPException(status_code=404, detail="No active reporting cycle found")
        return format_reporting_cycle(cycle, include_last_complete=True)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching active cycle: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch active reporting cycle: {str(e)}")


@router.get("/reporting-cycles")
async def list_reporting_cycles(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    List all reporting cycles for the period picker dropdown.

    Returns summary fields only (id, name, half, year, isActive, startMonth, endMonth).
    """
    try:
        repo = Top40Repository(session)
        cycles = repo.get_all_reporting_cycles()
        return {
            "data": [
                {
                    "id": c.id,
                    "name": c.name,
                    "half": c.half,
                    "year": c.year,
                    "isActive": c.is_active,
                    "startMonth": c.start_month,
                    "endMonth": c.end_month,
                }
                for c in cycles
            ]
        }
    except Exception as e:
        logger.error(f"Error listing reporting cycles: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to list reporting cycles: {str(e)}")


@router.post("/reporting-cycles", status_code=201)
async def create_reporting_cycle(
    body: ReportingCycleCreateRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Create a new reporting cycle (H2 onboarding).

    Admin only. New cycles are created as inactive; use PATCH to activate.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Only admins can create reporting cycles")

        repo = Top40Repository(session)
        cycle = repo.create_reporting_cycle(
            name=body.name,
            half=body.half,
            year=body.year,
            start_month=body.startMonth,
            end_month=body.endMonth,
            baseline_month=body.baselineMonth,
            baseline_label=body.baselineLabel,
            target_label=body.targetLabel,
            current_period=body.currentPeriod,
            created_by=username,
        )
        return format_reporting_cycle(cycle, include_last_complete=True)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating reporting cycle: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to create reporting cycle: {str(e)}")


@router.patch("/reporting-cycles/{cycle_id}")
async def update_reporting_cycle(
    cycle_id: int,
    body: ReportingCyclePatchRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update a cycle's labels, current period, or active status.

    Admin only. Setting ``isActive=true`` automatically deactivates all other cycles.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Only admins can update reporting cycles")

        updates: Dict[str, Any] = {}
        for field, db_key in [
            ("baselineLabel", "baseline_label"),
            ("targetLabel", "target_label"),
            ("currentPeriod", "current_period"),
            ("isActive", "is_active"),
        ]:
            val = getattr(body, field)
            if val is not None:
                updates[db_key] = val

        if not updates:
            raise HTTPException(status_code=400, detail="No valid fields to update")

        repo = Top40Repository(session)
        cycle = repo.update_reporting_cycle(cycle_id, updates)
        if not cycle:
            raise HTTPException(status_code=404, detail="Reporting cycle not found")
        return format_reporting_cycle(cycle, include_last_complete=True)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating reporting cycle {cycle_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update reporting cycle: {str(e)}")


# ==================== Initiative Endpoints ====================

@router.get("/initiatives")
async def get_all_initiatives(
    cycle_id: Optional[int] = Query(None, description="Reporting cycle ID; defaults to the active cycle"),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Get all Top40 initiatives with their metrics and monthly actuals.

    ``cycle_id`` defaults to the active reporting cycle when omitted.
    Each metric includes a ``monthlyActuals`` array ordered by period ASC.
    """
    try:
        username, groups = user_info
        logger.info(f"Fetching Top40 initiatives for user: {username}, cycle_id: {cycle_id}")

        repo = Top40Repository(session)

        # Resolve cycle
        if cycle_id is not None:
            cycle = repo.get_reporting_cycle(cycle_id)
        else:
            cycle = repo.get_active_reporting_cycle()

        resolved_cycle_id = cycle.id if cycle else None

        initiatives = repo.get_all_initiatives(cycle_id=resolved_cycle_id)

        # Bulk-fetch all monthly actuals for all initiatives in one query
        monthly_actuals_by_initiative: Dict[int, Dict[int, list]] = {}
        if initiatives and resolved_cycle_id is not None:
            initiative_ids = [i.id for i in initiatives]
            monthly_actuals_by_initiative = repo.get_monthly_actuals_bulk(
                initiative_ids, resolved_cycle_id
            )

        # Build previous_impact_health_flag lookup from the snapshot taken in
        # the month before last_complete_period (one query, not per-initiative).
        prev_health_flag_map: Dict[int, Optional[str]] = {}
        if cycle is not None and resolved_cycle_id is not None:
            from dateutil.relativedelta import relativedelta
            from app.storage.models import DataCycleConfig
            config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
            monthly_refresh_day = config.monthly_refresh_day if config else 6
            last_complete_period = compute_last_complete_period(datetime.now(), monthly_refresh_day)
            prev_period = (
                datetime.strptime(last_complete_period + "-01", "%Y-%m-%d") - relativedelta(months=1)
            ).strftime("%Y-%m")
            prev_snapshot = repo.get_prev_period_snapshot(resolved_cycle_id, prev_period)
            if prev_snapshot:
                for init_data in prev_snapshot.data.get("initiatives", []):
                    init_id = init_data.get("id")
                    if init_id is not None:
                        prev_health_flag_map[init_id] = init_data.get("impactHealthFlag")

        data = []
        for initiative in initiatives:
            metrics = repo.get_metrics_for_initiative(initiative.id)
            actuals_map = monthly_actuals_by_initiative.get(initiative.id, {})
            data.append(format_initiative(
                initiative,
                metrics,
                monthly_actuals_map=actuals_map,
                previous_impact_health_flag_map=prev_health_flag_map,
            ))

        headers = {
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "X-Data-Source": "database",
        }
        return JSONResponse(
            content={
                "data": data,
                "meta": {
                    "total": len(data),
                    "cycleId": resolved_cycle_id,
                    "lastUpdated": datetime.utcnow().isoformat() + "Z",
                },
            },
            headers=headers,
        )

    except Exception as e:
        logger.error(f"Error fetching initiatives: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch initiatives: {str(e)}")


@router.get("/initiatives/{initiative_id}")
async def get_initiative(
    initiative_id: int,
    cycle_id: Optional[int] = Query(None),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """Get a single initiative with metrics and monthly actuals."""
    try:
        repo = Top40Repository(session)
        initiative = repo.get_initiative(initiative_id)
        if not initiative:
            raise HTTPException(status_code=404, detail="Initiative not found")

        if cycle_id is None:
            cycle = repo.get_active_reporting_cycle()
            resolved_cycle_id = cycle.id if cycle else None
        else:
            resolved_cycle_id = cycle_id

        metrics = repo.get_metrics_for_initiative(initiative.id)
        actuals_map: Dict[int, list] = {}
        if resolved_cycle_id is not None:
            bulk = repo.get_monthly_actuals_bulk([initiative.id], resolved_cycle_id)
            actuals_map = bulk.get(initiative.id, {})

        return {"data": format_initiative(initiative, metrics, monthly_actuals_map=actuals_map)}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching initiative {initiative_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch initiative: {str(e)}")


@router.patch("/initiatives/{initiative_id}")
async def update_initiative(
    initiative_id: int,
    updates: UpdateInitiativeRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update initiative fields.

    Accepts ``null`` for ``impactHealthFlag`` and ``impactSummary`` to support
    the monthly reset (Feature 4 — cron on 2nd of month).

    Permissions:
    - Admins can update all fields
    - Initiative owners can update: impact_health_flag, impact_summary
    """
    try:
        username, groups = user_info

        logger.info(f"Updating initiative {initiative_id} by user: {username}, groups: {groups[:50]}...")

        repo = Top40Repository(session)

        # Build update dict — use model_fields_set to capture explicit nulls
        update_data: Dict[str, Any] = {"updated_by": username}
        field_map = {
            "initiative": "initiative",
            "tfLead": "tf_lead",
            "spillover": "spillover",
            "initiativePhase": "initiative_phase",
            "pm": "pm",
            "pa": "pa",
            "paEmail": "pa_email",
            "impactHealthFlag": "impact_health_flag",
            "impactSummary": "impact_summary",
        }
        for pydantic_field, db_field in field_map.items():
            if pydantic_field in updates.model_fields_set:
                update_data[db_field] = getattr(updates, pydantic_field)

        # Determine which fields are being updated (exclude updated_by)
        fields_being_updated = set(update_data.keys()) - {"updated_by"}

        # Feature 2 — AOP flags (admin-only)
        if "is_aop_initiative" in updates.model_fields_set:
            update_data["is_aop_initiative"] = bool(updates.is_aop_initiative)
            fields_being_updated.add("is_aop_initiative")

        # Multi-year AOP flag (admin-only)
        if "is_aop_future" in updates.model_fields_set:
            update_data["is_aop_future"] = bool(updates.is_aop_future)
            fields_being_updated.add("is_aop_future")

        if "aop_verticals" in updates.model_fields_set:
            verticals = updates.aop_verticals or []
            invalid = [v for v in verticals if v not in _ALLOWED_AOP_VERTICALS]
            if invalid:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid aop_verticals values: {invalid}. "
                           f"Allowed: {sorted(_ALLOWED_AOP_VERTICALS)}",
                )
            update_data["aop_verticals"] = verticals
            fields_being_updated.add("aop_verticals")

        # Impact tracking state (admin-only)
        if "impact_tracking_state" in updates.model_fields_set:
            state = updates.impact_tracking_state
            if state not in ('Active', 'Discontinued', 'Hold'):
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid impact_tracking_state: {state}. "
                           f"Allowed: Active, Discontinued, Hold",
                )
            update_data["impact_tracking_state"] = state
            fields_being_updated.add("impact_tracking_state")

        # AOP tri-state enum (migration 073)
        _ALLOWED_AOP_IMPACT = {'AOP Critical', 'AOP Relevant', 'No AOP Impact'}
        if "aop_impact" in updates.model_fields_set:
            if updates.aop_impact is not None and updates.aop_impact not in _ALLOWED_AOP_IMPACT:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid aop_impact: {updates.aop_impact}. "
                           f"Allowed: {sorted(_ALLOWED_AOP_IMPACT)}",
                )
            update_data["aop_impact"] = updates.aop_impact
            fields_being_updated.add("aop_impact")

        if "aop_future_impact" in updates.model_fields_set:
            if updates.aop_future_impact is not None and updates.aop_future_impact not in _ALLOWED_AOP_IMPACT:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid aop_future_impact: {updates.aop_future_impact}. "
                           f"Allowed: {sorted(_ALLOWED_AOP_IMPACT)}",
                )
            update_data["aop_future_impact"] = updates.aop_future_impact
            fields_being_updated.add("aop_future_impact")

        # Garnet impact classification
        if "garnet_impact" in updates.model_fields_set:
            _ALLOWED_GARNET = {'Protect', 'Stretch'}
            if updates.garnet_impact is not None and updates.garnet_impact not in _ALLOWED_GARNET:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid garnet_impact: {updates.garnet_impact}. "
                           f"Allowed: {sorted(_ALLOWED_GARNET)}",
                )
            update_data["garnet_impact"] = updates.garnet_impact
            fields_being_updated.add("garnet_impact")

        # Check permissions for the fields being updated
        check_initiative_update_permission(groups, fields_being_updated)

        # Fetch old values for audit trail (before update)
        old_initiative = repo.get_initiative(initiative_id)
        if not old_initiative:
            raise HTTPException(status_code=404, detail="Initiative not found")

        # Track old values for audited fields
        old_values = {}
        if "impact_health_flag" in update_data:
            old_values["impact_health_flag"] = old_initiative.impact_health_flag
        if "impact_summary" in update_data:
            old_values["impact_summary"] = old_initiative.impact_summary

        # Perform update
        initiative = repo.update_initiative(initiative_id, update_data)
        if not initiative:
            raise HTTPException(status_code=404, detail="Initiative not found")

        # Log audit trail for tracked fields (separate transaction)
        if "impact_health_flag" in update_data and "impact_health_flag" in old_values:
            log_field_change(
                table_name="top40_initiatives",
                record_id=initiative_id,
                field_name="impact_health_flag",
                old_value=old_values["impact_health_flag"],
                new_value=update_data["impact_health_flag"],
                changed_by=username,
                source="manual",
            )
        if "impact_summary" in update_data and "impact_summary" in old_values:
            log_field_change(
                table_name="top40_initiatives",
                record_id=initiative_id,
                field_name="impact_summary",
                old_value=old_values["impact_summary"],
                new_value=update_data["impact_summary"],
                changed_by=username,
                source="manual",
            )

        metrics = repo.get_metrics_for_initiative(initiative.id)

        return {
            "success": True,
            "data": format_initiative(initiative, metrics),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating initiative {initiative_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update initiative: {str(e)}")


# ==================== Metric Endpoints ====================

@router.patch("/initiatives/{initiative_id}/metrics/{metric_id}")
async def update_metric(
    initiative_id: int,
    metric_id: int,
    http_request: Request,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update a metric's definition fields and/or upsert a period-based value row.

    New fields:
    - ``period``: 'YYYY-MM' to upsert; defaults to last_complete_period of active cycle.
    - ``expectedValue``: numeric expected value for the period.
    - ``actualValue``: numeric actual (manual override).
    - ``aggregationType``, ``hasMidasMetric``, ``unitType``: metric-level properties.

    Existing fields still supported: ``name``, ``baseline``, ``target``, ``midasMetricUrl``.
    Revision tracking applies to baseline and target changes.
    Baseline is not editable when ``is_live=True``.

    Permissions:
    - Admins can update all fields
    - Initiative owners can update: midas_metric_url
    """
    try:
        username, groups = user_info

        raw_body = await http_request.body()
        raw_body_str = raw_body.decode("utf-8") if raw_body else "{}"
        body_dict = json.loads(raw_body_str) if raw_body_str else {}
        updates = UpdateMetricRequest(**body_dict)

        # Map frontend field names to backend field names for permission check
        field_name_map = {
            "name": "metric_name",
            "baseline": "baseline",
            "target": "target",
            "midasMetricUrl": "midas_metric_url",
            "expectedJan26": "expected_jan26",
            "aggregationType": "aggregation_type",
            "hasMidasMetric": "has_midas_metric",
            "unitType": "unit_type",
            "source": "source",
            "period": "period",
            "expectedValue": "expected_value",
            "actualValue": "actual_value",
            "actualFormatted": "actual_formatted",
            "dimensionActuals": "dimension_actuals",
        }

        # Determine which fields are being updated
        fields_being_updated = set()
        for pydantic_field in updates.model_fields_set:
            db_field = field_name_map.get(pydantic_field, pydantic_field)
            fields_being_updated.add(db_field)

        # Check permissions for the fields being updated
        check_metric_update_permission(groups, fields_being_updated)

        logger.info(
            f"Updating metric id={metric_id} for initiative {initiative_id} by user: {username}"
        )

        repo = Top40Repository(session)
        metric = repo.get_metric_by_id_and_initiative(metric_id, initiative_id)
        if not metric:
            raise HTTPException(
                status_code=404,
                detail=f"Metric id={metric_id} not found for initiative {initiative_id}",
            )

        # Check if user is admin/superadmin
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        # Only admins/superadmins can edit baseline for live metrics
        # Non-admins are blocked to prevent conflicts with Midas data
        if updates.baseline is not None and metric.is_live:
            if not (is_superadmin or is_admin):
                raise HTTPException(
                    status_code=403,
                    detail="Baseline cannot be edited for metrics with live Midas data. Contact an admin to update baseline.",
                )

        # Feature 3: block manual actuals when metric has a Midas source
        _actual_fields_set = updates.model_fields_set & {"actualValue", "actualFormatted"}
        if updates.source == "manual" and _actual_fields_set:
            has_midas_source = bool(
                getattr(metric, "midas_metric_url", None)
                or getattr(metric, "midas_dimensions", None)
            )
            if has_midas_source:
                raise HTTPException(
                    status_code=403,
                    detail="This metric uses Midas as its data source; manual edits are not allowed",
                )

        # ── Update metric definition fields ─────────────────────────────────
        definition_updates: Dict[str, Any] = {}
        if updates.name is not None:
            definition_updates["metric_name"] = updates.name
        if updates.baseline is not None:
            definition_updates["baseline"] = updates.baseline
        if updates.target is not None:
            definition_updates["target"] = updates.target
        if updates.midasMetricUrl is not None:
            definition_updates["midas_metric_url"] = updates.midasMetricUrl
            definition_updates["midas_metric_id"] = Top40Service.extract_metric_id_from_url(
                updates.midasMetricUrl
            )
        if updates.expectedJan26 is not None:
            definition_updates["expected_jan26"] = updates.expectedJan26
        if updates.aggregationType is not None:
            definition_updates["aggregation_type"] = updates.aggregationType
        if updates.hasMidasMetric is not None:
            definition_updates["has_midas_metric"] = updates.hasMidasMetric
        if updates.unitType is not None:
            definition_updates["unit_type"] = updates.unitType

        # ── Upsert period-based value row ────────────────────────────────────
        period_upserted = None
        explicitly_set = updates.model_fields_set
        # Treat an explicit null as a "clear" operation, not just "not provided".
        # model_fields_set distinguishes {"expectedValue": null} from a body that
        # omits the field entirely.
        clearing_expected = "expectedValue" in explicitly_set and updates.expectedValue is None

        # actualFormatted and actualValue are mutually exclusive.  actualFormatted wins
        # when provided (actual_value stored as NULL, formatted text stored verbatim).
        if "actualFormatted" in explicitly_set and "actualValue" in explicitly_set and updates.actualValue is not None:
            raise HTTPException(
                status_code=400,
                detail="Provide either 'actualValue' or 'actualFormatted', not both",
            )

        has_period_fields = (
            updates.expectedValue is not None
            or updates.actualValue is not None
            or updates.actualFormatted is not None
            or clearing_expected
        )

        if has_period_fields or updates.period is not None:
            # Resolve target period
            period = updates.period
            if period is None:
                cycle = repo.get_active_reporting_cycle()
                if not cycle:
                    raise HTTPException(
                        status_code=400,
                        detail="No active reporting cycle found; provide 'period' explicitly",
                    )
                # Query monthly_refresh_day configuration
                from app.storage.models import DataCycleConfig
                config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
                monthly_refresh_day = config.monthly_refresh_day if config else 6

                from datetime import datetime
                today = datetime.now()
                period = compute_last_complete_period(today, monthly_refresh_day)
                cycle_id_for_upsert = cycle.id
            else:
                # Determine cycle_id from the metric or active cycle
                cycle_id_for_upsert = metric.reporting_cycle_id
                if cycle_id_for_upsert is None:
                    cycle = repo.get_active_reporting_cycle()
                    cycle_id_for_upsert = cycle.id if cycle else None
                if cycle_id_for_upsert is None:
                    raise HTTPException(
                        status_code=400,
                        detail="Cannot determine reporting cycle for upsert",
                    )

            if has_period_fields:
                unit_type = getattr(metric, "unit_type", None)
                # When actualFormatted is supplied, store NULL in actual_value and the
                # raw text in actual_formatted (supports multi-line / non-numeric display).
                if updates.actualFormatted is not None:
                    resolved_actual_value = None
                    resolved_actual_formatted = updates.actualFormatted
                else:
                    resolved_actual_value = updates.actualValue
                    resolved_actual_formatted = format_metric_value(updates.actualValue, unit_type)

                # Capture old actuals for audit trail (before upsert)
                from app.storage.models import Top40SuccessMetric
                old_actuals = (
                    session.query(Top40SuccessMetric)
                    .filter(
                        Top40SuccessMetric.initiative_id == initiative_id,
                        Top40SuccessMetric.metric_id == metric_id,
                        Top40SuccessMetric.period == period,
                    )
                    .first()
                )
                old_actual_value = old_actuals.actual_value if old_actuals else None
                old_actual_formatted = old_actuals.actual_formatted if old_actuals else None

                period_upserted = repo.upsert_success_metric(
                    initiative_id=initiative_id,
                    metric_id=metric_id,
                    reporting_cycle_id=cycle_id_for_upsert,
                    period=period,
                    expected_value=updates.expectedValue,
                    expected_formatted=format_metric_value(updates.expectedValue, unit_type),
                    actual_value=resolved_actual_value,
                    actual_formatted=resolved_actual_formatted,
                    source="manual",
                    clear_expected=clearing_expected,
                    dimension_actuals=updates.dimensionActuals,
                )

                # Log audit trail for manual actuals only (separate transaction)
                if updates.source == "manual" or updates.source is None:
                    # Log actual_value changes
                    if "actualValue" in explicitly_set:
                        log_field_change(
                            table_name="top40_success_metrics",
                            record_id=metric_id,
                            field_name="actual_value",  # Database field name
                            old_value=old_actual_value,
                            new_value=resolved_actual_value,
                            changed_by=username,
                            source="manual",
                            initiative_id=initiative_id,
                            period=period,
                        )

                    # Log actual_formatted changes
                    if "actualFormatted" in explicitly_set:
                        log_field_change(
                            table_name="top40_success_metrics",
                            record_id=metric_id,
                            field_name="actual_formatted",  # Database field name
                            old_value=old_actual_formatted,
                            new_value=resolved_actual_formatted,
                            changed_by=username,
                            source="manual",
                            initiative_id=initiative_id,
                            period=period,
                        )

        # Apply definition field updates
        if definition_updates:
            # Capture old values for audit trail (before update)
            old_metric_values = {}
            if "metric_name" in definition_updates:
                old_metric_values["metric_name"] = metric.metric_name
            if "baseline" in definition_updates:
                old_metric_values["baseline"] = metric.baseline
            if "target" in definition_updates:
                old_metric_values["target"] = metric.target
            if "midas_metric_url" in definition_updates:
                old_metric_values["midas_metric_url"] = metric.midas_metric_url

            # Perform update
            metric = repo.update_metric_with_revision_tracking(
                metric.id, definition_updates, username
            )

            # Log audit trail for tracked fields (separate transaction)
            for field_name in ["metric_name", "baseline", "target", "midas_metric_url"]:
                if field_name in definition_updates and field_name in old_metric_values:
                    log_field_change(
                        table_name="top40_metrics",
                        record_id=metric.id,
                        field_name=field_name,  # Database field name
                        old_value=old_metric_values[field_name],
                        new_value=definition_updates[field_name],
                        changed_by=username,
                        source="manual",
                        initiative_id=initiative_id,
                    )

        elif period_upserted is None:
            raise HTTPException(status_code=400, detail="No valid fields to update")

        response: Dict[str, Any] = {
            "success": True,
            "data": {
                "metricId": metric.id,
                "metricName": metric.metric_name,
                "baseline": metric.baseline,
                "target": metric.target,
                "midasMetricUrl": metric.midas_metric_url,
                "unitType": metric.unit_type,
                "aggregationType": metric.aggregation_type,
                "hasMidasMetric": metric.has_midas_metric,
                "originalBaseline": metric.original_baseline,
                "originalTarget": metric.original_target,
                "baselineRevisedAt": format_updated_at(metric.baseline_revised_at),
                "targetRevisedAt": format_updated_at(metric.target_revised_at),
                "isLive": metric.is_live,
                "lastUpdated": format_updated_at(metric.updated_at),
            },
        }
        if period_upserted is not None:
            response["periodUpserted"] = {
                "period": period_upserted.period,
                "actualValue": float(period_upserted.actual_value) if period_upserted.actual_value is not None else None,
                "expectedValue": float(period_upserted.expected_value) if period_upserted.expected_value is not None else None,
                "source": period_upserted.source,
            }
        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating metric: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update metric: {str(e)}")


# ==================== Midas Dimensions Endpoints (Feature 1) ====================


@router.get("/midas/dimensions")
async def get_midas_dimensions(
    url: str = Query(..., description="Encoded Midas metric URL to discover dimensions for"),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Discover available dimension breakdowns for a Midas metric URL.

    Proxy-calls Midas to enumerate filter/dimension metadata for the given base
    metric URL.  Admin-only.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Only admins can discover Midas dimensions")

        if not url or "metrics.example.com/metrics/" not in url:
            raise HTTPException(status_code=400, detail="Invalid or missing Midas metric URL")

        metric_id = Top40Service.extract_metric_id_from_url(url)
        if not metric_id:
            raise HTTPException(status_code=400, detail="Could not extract metric ID from URL")

        result = await Top40Service.fetch_metric_dimensions(metric_id)
        if not result.get("success"):
            raise HTTPException(
                status_code=502,
                detail=result.get("error", "Midas API unreachable or returned an error"),
            )

        return {"data": result.get("data", [])}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching Midas dimensions for {url}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch dimensions: {str(e)}")


def _build_dimensions_payload(body: SaveDimensionsRequest) -> Optional[Dict]:
    """Convert a ``SaveDimensionsRequest`` to the JSONB object stored in the DB.

    Empty ``dimensions`` → ``None`` (clears the column, falls back to Path B).
    Otherwise returns the v2 object shape::

        {
            "dimensions": [{"key": "vertical", "displayOrder": 0}],
            "dimensionFilters": {"vertical": "EnterpriseMart"}
        }
    """
    if not body.dimensions:
        return None
    return {
        "dimensions": [d.model_dump() for d in body.dimensions],
        "dimensionFilters": body.dimensionFilters or {},
    }


@router.put("/initiatives/{initiative_id}/metrics/{metric_id}/midas-dimensions")
async def update_midas_dimensions(
    initiative_id: int,
    metric_id: int,
    body: SaveDimensionsRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """Atomically replace ``midas_dimensions`` on a metric row (v2).

    Stores the v2 JSONB shape ``{dimensions, dimensionFilters}``.
    Passing ``dimensions: []`` clears the field, reverting the metric to the
    single-URL (Path B) refresh path.  Admin-only.
    """
    try:
        username, groups = user_info
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups
        is_owner = TOP40_OWNER_GROUP in groups
        if not (is_superadmin or is_admin or is_owner):
            raise HTTPException(status_code=403, detail="Only admins or initiative owners can update metric dimensions")

        # Validate: each dimension entry must have a non-empty key.
        for item in body.dimensions:
            if not item.key or not item.key.strip():
                raise HTTPException(status_code=400, detail="Each dimension entry must have a non-empty 'key'")

        # Validate: dimensionFilters values must be string (=) or list[str] (IN).
        for k, v in (body.dimensionFilters or {}).items():
            if not isinstance(k, str):
                raise HTTPException(status_code=400, detail="dimensionFilters keys must be strings")
            if isinstance(v, list):
                if not all(isinstance(item, str) for item in v):
                    raise HTTPException(
                        status_code=400,
                        detail=f"dimensionFilters['{k}']: array values must all be strings",
                    )
            elif not isinstance(v, str):
                raise HTTPException(
                    status_code=400,
                    detail=f"dimensionFilters['{k}']: value must be a string or array of strings",
                )

        repo = Top40Repository(session)
        metric = repo.get_metric_by_id_and_initiative(metric_id, initiative_id)
        if not metric:
            raise HTTPException(
                status_code=404,
                detail=f"Metric id={metric_id} not found for initiative {initiative_id}",
            )

        payload = _build_dimensions_payload(body)
        updated = repo.update_metric_dimensions(metric_id, initiative_id, payload)
        if not updated:
            raise HTTPException(status_code=404, detail="Metric not found")

        return {
            "success": True,
            "data": {
                "metricId": updated.id,
                "midasDimensions": updated.midas_dimensions,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving dimensions for metric {metric_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to save dimensions: {str(e)}")


@router.patch("/initiatives/{initiative_id}/metrics/{metric_id}/dimensions")
async def save_metric_dimensions_legacy(
    initiative_id: int,
    metric_id: int,
    body: SaveDimensionsRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """Deprecated — delegates to the v2 PUT endpoint handler.

    Kept for backward compatibility during frontend transition.
    New callers should use ``PUT /midas-dimensions``.
    """
    return await update_midas_dimensions(
        initiative_id=initiative_id,
        metric_id=metric_id,
        body=body,
        session=session,
        user_info=user_info,
    )


# ==================== Multiple Midas URLs Endpoints ====================

@router.put("/initiatives/{initiative_id}/metrics/{metric_id}/midas-urls")
async def update_midas_urls(
    initiative_id: int,
    metric_id: int,
    body: UpdateMidasUrlsRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update primary and/or secondary Midas URLs for a metric.

    Permission:
    - If allow_multiple_midas_urls = false: Admin only
    - If allow_multiple_midas_urls = true: Admin OR Initiative Owner
    """
    try:
        username, groups = user_info

        # Validate input URLs
        if not validate_https_url(body.primaryUrl):
            raise HTTPException(
                status_code=400,
                detail="Invalid primary URL format. Must be HTTPS and under 2048 characters.",
            )
        if body.secondaryUrl and not validate_https_url(body.secondaryUrl):
            raise HTTPException(
                status_code=400,
                detail="Invalid secondary URL format. Must be HTTPS and under 2048 characters.",
            )

        repo = Top40Repository(session)

        # Get existing metric to check permissions
        metric = repo.get_metric_by_id_and_initiative(metric_id, initiative_id)
        if not metric:
            raise HTTPException(status_code=404, detail="Metric not found")

        # Check permission
        if not can_edit_midas_urls(groups, metric.allow_multiple_midas_urls):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to update Midas URLs. "
                       "Admin access required, or initiative owner with multiple URLs enabled.",
            )

        # Validate secondary URL logic
        if body.secondaryUrl and not metric.allow_multiple_midas_urls:
            raise HTTPException(
                status_code=400,
                detail="Secondary URL cannot be set when allowMultipleMidasUrls is false. "
                       "Admin must enable multiple URLs first.",
            )

        # Update URLs
        updated_metric = repo.update_midas_urls(
            metric_id=metric_id,
            initiative_id=initiative_id,
            primary_url=body.primaryUrl,
            secondary_url=body.secondaryUrl,
            allow_multiple=body.allowMultipleMidasUrls,
        )

        if not updated_metric:
            raise HTTPException(status_code=404, detail="Metric not found")

        # Log the changes
        from app.apps.non_chat.top40.audit_service import log_field_change
        log_field_change(
            table_name="top40_metrics",
            record_id=metric_id,
            field_name="midas_metric_url",
            old_value=metric.midas_metric_url,
            new_value=updated_metric.midas_metric_url,
            changed_by=username,
            source="manual",
            initiative_id=initiative_id,
        )
        if body.secondaryUrl is not None:
            log_field_change(
                table_name="top40_metrics",
                record_id=metric_id,
                field_name="midas_secondary_url",
                old_value=getattr(metric, "midas_secondary_url", None),
                new_value=body.secondaryUrl,
                changed_by=username,
                source="manual",
                initiative_id=initiative_id,
            )

        # Return updated metric
        return {
            "id": updated_metric.id,
            "name": updated_metric.metric_name,
            "midasMetricUrl": updated_metric.midas_metric_url,
            "midasMetricId": updated_metric.midas_metric_id,
            "midasSecondaryUrl": updated_metric.midas_secondary_url,
            "midasSecondaryMetricId": updated_metric.midas_secondary_metric_id,
            "allowMultipleMidasUrls": updated_metric.allow_multiple_midas_urls,
            "hasMidasMetric": updated_metric.has_midas_metric,
            "updatedAt": format_updated_at(updated_metric.updated_at),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating Midas URLs: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update Midas URLs: {str(e)}")


@router.put("/initiatives/{initiative_id}/metrics/{metric_id}/midas-dimensions-per-url")
async def update_metric_dimensions_per_url(
    initiative_id: int,
    metric_id: int,
    body: UpdateMidasDimensionsPerUrlRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update dimensions for a specific Midas URL (primary or secondary).

    Permission: Same as URL update (Admin or Initiative Owner with multiple URLs enabled)
    """
    try:
        username, groups = user_info

        repo = Top40Repository(session)

        # Get existing metric
        metric = repo.get_metric_by_id_and_initiative(metric_id, initiative_id)
        if not metric:
            raise HTTPException(status_code=404, detail="Metric not found")

        # Check permission
        if not can_edit_midas_urls(groups, metric.allow_multiple_midas_urls):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to update Midas dimensions.",
            )

        # Validate urlType
        if body.urlType not in ("primary", "secondary"):
            raise HTTPException(
                status_code=400,
                detail="Invalid urlType. Must be 'primary' or 'secondary'.",
            )

        # Validate secondary URL exists if updating secondary dimensions
        if body.urlType == "secondary":
            if not metric.midas_secondary_url:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot configure dimensions for secondary URL: no secondary URL set.",
                )
            if not metric.allow_multiple_midas_urls:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot configure secondary dimensions when allowMultipleMidasUrls is false.",
                )

        # Update dimensions
        dimensions_list = [
            {"key": d.key, "displayOrder": d.displayOrder}
            for d in body.dimensions
        ]

        updated_metric = repo.update_midas_dimensions_per_url(
            metric_id=metric_id,
            initiative_id=initiative_id,
            url_type=body.urlType,
            dimensions=dimensions_list,
            dimension_filters=body.dimensionFilters,
        )

        if not updated_metric:
            raise HTTPException(status_code=404, detail="Metric not found")

        # Log the change
        from app.apps.non_chat.top40.audit_service import log_field_change
        log_field_change(
            table_name="top40_metrics",
            record_id=metric_id,
            field_name="midas_dimensions_per_url",
            old_value=None,
            new_value=json.dumps({"dimensions": dimensions_list, "filters": body.dimensionFilters}),
            changed_by=username,
            source="manual",
            initiative_id=initiative_id,
        )

        return {"status": "success", "updatedAt": format_updated_at(updated_metric.updated_at)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating Midas dimensions per URL: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update dimensions: {str(e)}")


@router.patch("/admin/initiatives/{initiative_id}/metrics/{metric_id}/midas-urls/allow-multiple")
async def update_metric_midas_config(
    initiative_id: int,
    metric_id: int,
    body: UpdateMidasConfigRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Enable or disable multiple Midas URLs for a specific metric.

    Permission: Admin only
    Side Effects: Updates single metric, audit logged via TopxSuccessMetricsHistory
    """
    try:
        username, groups = user_info

        # Check admin permission
        if not can_manage_midas_config(groups):
            raise HTTPException(
                status_code=403,
                detail="Admin access required to manage Midas configuration.",
            )

        repo = Top40Repository(session)

        # Get metric and verify it belongs to this initiative
        metric = repo.get_metric_by_id_and_initiative(metric_id, initiative_id)
        if not metric:
            raise HTTPException(status_code=404, detail="Metric not found in this initiative")

        # Update the single metric
        old_value = metric.allow_multiple_midas_urls
        metric.allow_multiple_midas_urls = body.allowMultipleMidasUrls
        session.flush()

        # Log the change to audit trail
        from app.apps.non_chat.top40.audit_service import log_field_change
        log_field_change(
            table_name="top40_metrics",
            record_id=metric_id,
            field_name="allow_multiple_midas_urls",
            old_value=old_value,
            new_value=body.allowMultipleMidasUrls,
            changed_by=username,
            source="manual",
            initiative_id=initiative_id,
        )

        session.commit()

        logger.info(
            f"Updated Midas config for metric {metric_id} in initiative {initiative_id}: "
            f"allowMultipleMidasUrls={body.allowMultipleMidasUrls} by {username}"
        )

        # Return updated metric
        return {
            "id": metric.id,
            "name": metric.metric_name,
            "midasMetricUrl": metric.midas_metric_url,
            "midasSecondaryUrl": metric.midas_secondary_url,
            "allowMultipleMidasUrls": body.allowMultipleMidasUrls,
            "hasMidasMetric": metric.has_midas_metric,
            "updatedAt": format_updated_at(metric.updated_at),
        }
    except HTTPException:
        raise
    except Exception as e:
        session.rollback()
        logger.error(f"Error updating metric Midas config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update Midas configuration: {str(e)}")


@router.get("/admin/midas-config-audit")
async def get_midas_config_audit(
    initiative_id: Optional[int] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Fetch audit trail of Midas configuration changes (allow_multiple_midas_urls enable/disable).

    Permission: Admin only
    Query Params: initiative_id (optional), limit (default 100), offset (default 0)

    Returns: Audit trail from TopxSuccessMetricsHistory for allow_multiple_midas_urls field changes
    """
    try:
        username, groups = user_info

        # Check admin permission
        if not can_manage_midas_config(groups):
            raise HTTPException(
                status_code=403,
                detail="Admin access required to view Midas audit trail.",
            )

        repo = Top40Repository(session)
        from app.storage.models import TopxSuccessMetricsHistory

        # Query audit trail for allow_multiple_midas_urls changes
        query = session.query(TopxSuccessMetricsHistory).filter(
            TopxSuccessMetricsHistory.field_name == "allow_multiple_midas_urls"
        )

        if initiative_id is not None:
            query = query.filter(TopxSuccessMetricsHistory.initiative_id == initiative_id)

        # Get total count before pagination
        total = query.count()

        # Fetch paginated results, most recent first
        audit_entries = (
            query.order_by(desc(TopxSuccessMetricsHistory.changed_at))
            .limit(limit)
            .offset(offset)
            .all()
        )

        # Transform to response format with initiative names
        result = []
        for entry in audit_entries:
            initiative = repo.get_initiative(entry.initiative_id)
            # Get metric count for this initiative
            metrics = repo.get_metrics_for_initiative(entry.initiative_id)

            result.append({
                "initiativeId": entry.initiative_id,
                "initiativeName": initiative.initiative if initiative else "Unknown",
                "metricCount": len(metrics),
                "allowMultipleMidasUrls": entry.new_value == "True",  # Audit stores as string
                "enabledBy": entry.changed_by,
                "enabledAt": entry.changed_at.isoformat() + "Z" if entry.changed_at else None,
                "disabledAt": None,  # Not tracked in this model
            })

        return {"data": result, "total": total}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching Midas audit trail: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch audit trail: {str(e)}")


# ==================== Midas Batch Endpoint (extended) ====================

# Rate limiting (in-memory, per-process)
_last_manual_refresh_time: Optional[datetime] = None
MANUAL_REFRESH_COOLDOWN_SECONDS = 300  # 5 minutes


@router.post("/midas/metrics/batch")
async def fetch_midas_metrics_batch(
    request: MidasBatchRequest,
    http_request: Request,
    session: Session = Depends(get_session),
    session_id: Optional[str] = Header(None, alias="x-session-id"),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Fetch Midas metrics in batch.

    Periods are now derived server-side from the active cycle (start_month →
    current_period) instead of being supplied by the frontend.  Any ``periods``
    field on incoming metric requests is ignored.

    After fetching, the backend upserts into ``top40_success_metrics`` by
    (metric_id, period) and also writes back the actuals_jan26 legacy column
    during the transition period.
    """
    try:
        username, groups = user_info
        logger.info(f"Batch fetching {len(request.metrics)} Midas metrics for user: {username}")

        sid = session_id or http_request.cookies.get("auth-session")
        if not sid:
            logger.warning("No session ID found, Midas authentication may fail")

        repo = Top40Repository(session)

        # Resolve periods from the active cycle
        cycle = repo.get_active_reporting_cycle()
        if cycle:
            # Query monthly_refresh_day configuration
            from app.storage.models import DataCycleConfig
            config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
            monthly_refresh_day = config.monthly_refresh_day if config else 6

            # Compute lastCompletePeriod dynamically respecting monthly_refresh_day
            # Respects data collection lag: fetch only completed periods
            from datetime import datetime
            today = datetime.now()
            last_complete = compute_last_complete_period(today, monthly_refresh_day)
            server_periods = compute_cycle_periods(cycle.start_month, last_complete)
            resolved_cycle_id = cycle.id
        else:
            # Fallback: use the periods from the first request item if no cycle exists
            server_periods = request.metrics[0].periods if request.metrics else ["2026-01"]
            resolved_cycle_id = None
            last_complete = None

        # Build a lookup: midas_url → list of metric rows (needed for write-back AND
        # for resolving dimensions/filters before the fetch call).
        all_metrics = repo.get_metrics_with_midas_url()
        url_to_metrics: Dict[str, list] = {}
        for m in all_metrics:
            url_to_metrics.setdefault(m.midas_metric_url, []).append(m)

        # Override periods; also attach dimension config from the DB record so
        # that v2 Path A metrics (e.g. vertical = EnterpriseMart) are queried correctly.
        enriched_metrics = []
        for m in request.metrics:
            db_rows = url_to_metrics.get(m.metricUrl, [])
            first_db = db_rows[0] if db_rows else None
            raw_dims = getattr(first_db, "midas_dimensions", None)
            path_b_dims, path_b_filters, path_a_items, path_a_kv = parse_midas_dimensions(raw_dims)
            enriched_metrics.append(
                MidasMetricRequest(
                    metricUrl=m.metricUrl,
                    periods=server_periods,
                    dimensions=path_b_dims,
                    filters=path_b_filters,
                    path_a_items=path_a_items,
                    path_a_filters=path_a_kv,
                    path_a_unit_type=getattr(first_db, "unit_type", None),
                )
            )

        result = await Top40Service.fetch_metrics_batch(enriched_metrics, sid)

        # Write back values to database
        data = result.get("data", {})
        if data and resolved_cycle_id is not None:

            for metric_url, period_data in data.items():
                if not isinstance(period_data, dict):
                    continue

                metrics_for_url = url_to_metrics.get(metric_url, [])
                if not metrics_for_url:
                    continue

                for period, period_values in period_data.items():
                    actual_fmt_override = period_values.get("actualFormatted")
                    raw_value = period_values.get("rawValue")
                    dim_actuals = period_values.get("dimensionActuals")  # Path A only

                    if actual_fmt_override is None and raw_value is None:
                        continue

                    for m in metrics_for_url:
                        try:
                            if actual_fmt_override is not None:
                                # Path A: always store the formatted label text.
                                # Also store actual_value when a single numeric is
                                # available (single-dimension case) so health-flag
                                # comparisons against target continue to work.
                                repo.upsert_success_metric(
                                    initiative_id=m.initiative_id,
                                    metric_id=m.id,
                                    reporting_cycle_id=resolved_cycle_id,
                                    period=period,
                                    actual_value=float(raw_value) if raw_value is not None else None,
                                    actual_formatted=actual_fmt_override,
                                    dimension_actuals=dim_actuals,
                                    source="midas",
                                )
                            else:
                                repo.upsert_success_metric(
                                    initiative_id=m.initiative_id,
                                    metric_id=m.id,
                                    reporting_cycle_id=resolved_cycle_id,
                                    period=period,
                                    actual_value=float(raw_value),
                                    actual_formatted=format_metric_value(
                                        float(raw_value), getattr(m, "unit_type", None)
                                    ),
                                    dimension_actuals=[],  # Clear any stale Path A dimension data
                                    source="midas",
                                )
                        except Exception as upsert_err:
                            logger.warning(
                                f"Upsert failed for metric {m.id} period {period}: {upsert_err}"
                            )

                # Legacy write-back (actuals_jan26) — keep until frontend drops it
                if last_complete and last_complete in period_data:
                    lc_data = period_data[last_complete]
                    actuals_val = lc_data.get("value") or (
                        str(lc_data["rawValue"]) if lc_data.get("rawValue") is not None else None
                    )
                    baseline_key = cycle.baseline_month if cycle else None
                    baseline_val = None
                    if baseline_key and baseline_key in period_data:
                        bl_data = period_data[baseline_key]
                        baseline_val = bl_data.get("value") or (
                            str(bl_data["rawValue"]) if bl_data.get("rawValue") is not None else None
                        )
                    if actuals_val is not None or baseline_val is not None:
                        try:
                            repo.update_metrics_by_midas_url(
                                midas_metric_url=metric_url,
                                baseline=baseline_val,
                                actuals_jan26=actuals_val,
                            )
                        except Exception as legacy_err:
                            logger.warning(f"Legacy write-back failed for {metric_url}: {legacy_err}")

        return result

    except Exception as e:
        logger.error(f"Error in batch fetch: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch Midas metrics: {str(e)}")


@router.post("/midas/refresh")
async def manual_midas_refresh(
    http_request: Request,
    session: Session = Depends(get_session),
    session_id: Optional[str] = Header(None, alias="x-session-id"),
    user_info: tuple = Depends(get_current_user_info),
    request: Optional[ManualRefreshRequest] = None,
):
    """
    Manually trigger a Midas metrics refresh.

    - Admin only, rate-limited to once per 5 minutes.
    - Periods are derived from the active reporting cycle.
    - If ``metricUrls`` provided, only those are refreshed; otherwise all.
    """
    global _last_manual_refresh_time

    try:
        username, groups = user_info

        # Enhanced logging for diagnostics
        logger.info(
            f"[Midas Refresh] Request received from user: {username}, "
            f"client_ip: {http_request.client.host if http_request.client else 'unknown'}, "
            f"origin: {http_request.headers.get('origin', 'not-set')}, "
            f"user_agent: {http_request.headers.get('user-agent', 'not-set')}"
        )

        if not is_tile_admin(username, groups, "top40_scorecard"):
            logger.warning(f"[Midas Refresh] Access denied for user: {username} (not admin)")
            raise HTTPException(status_code=403, detail="Only admins can trigger manual refresh")

        now = datetime.utcnow()
        if _last_manual_refresh_time is not None:
            elapsed = (now - _last_manual_refresh_time).total_seconds()
            if elapsed < MANUAL_REFRESH_COOLDOWN_SECONDS:
                remaining = int(MANUAL_REFRESH_COOLDOWN_SECONDS - elapsed)
                logger.warning(
                    f"[Midas Refresh] Rate limit hit by user: {username}, "
                    f"remaining cooldown: {remaining}s"
                )
                raise HTTPException(
                    status_code=429,
                    detail=f"Rate limit exceeded. Please wait {remaining} seconds before refreshing again.",
                )

        logger.info(f"[Midas Refresh] Starting refresh for user: {username}")

        repo = Top40Repository(session)
        all_metrics = repo.get_metrics_with_midas_url()

        if request and request.metricUrls:
            metrics_to_refresh = [m for m in all_metrics if m.midas_metric_url in request.metricUrls]
        else:
            metrics_to_refresh = all_metrics

        if not metrics_to_refresh:
            return {
                "success": True,
                "message": "No metrics to refresh",
                "refreshedCount": 0,
                "failedCount": 0,
                "timestamp": now.isoformat() + "Z",
            }

        # Query monthly_refresh_day configuration
        from app.storage.models import DataCycleConfig
        config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
        monthly_refresh_day = config.monthly_refresh_day if config else 6

        # Resolve periods from active cycle
        # Only fetch completed periods (respects monthly_refresh_day)
        cycle = repo.get_active_reporting_cycle()
        if cycle:
            today = datetime.now()
            last_complete = compute_last_complete_period(today, monthly_refresh_day)
            periods = compute_cycle_periods(cycle.start_month, last_complete)
        else:
            periods = ["2025-12", "2026-01"]

        url_to_metrics: Dict[str, list] = {}
        for m in metrics_to_refresh:
            url_to_metrics.setdefault(m.midas_metric_url, []).append(m)

        # Phase 3: Support dual URLs in manual refresh
        batch_requests = []
        request_metadata = {}  # Maps batch request index to {metric_id, url_type}

        for url, metrics_list in url_to_metrics.items():
            first_m = metrics_list[0]

            # Check if metric supports dual URLs
            if getattr(first_m, "allow_multiple_midas_urls", False) and getattr(first_m, "midas_secondary_url", None):
                # Phase 3: Dual-URL case - fetch from both primary and secondary
                per_url_config = getattr(first_m, "midas_dimensions_per_url", None) or {}

                for metric in metrics_list:
                    # PRIMARY URL
                    primary_config = per_url_config.get("primary", {})
                    if isinstance(primary_config, dict):
                        primary_dims_list = primary_config.get("dimensions", [])
                        primary_filters = primary_config.get("dimensionFilters", {})
                    else:
                        primary_dims_list = []
                        primary_filters = {}

                    path_b_dims_p, path_b_filters_p, path_a_items_p, path_a_kv_p = parse_midas_dimensions(
                        {"dimensions": primary_dims_list, "dimensionFilters": primary_filters} if primary_dims_list else None
                    )

                    request_idx_primary = len(batch_requests)
                    batch_requests.append(
                        MidasMetricRequest(
                            metricUrl=metric.midas_metric_url,
                            periods=periods,
                            dimensions=path_b_dims_p,
                            filters=path_b_filters_p,
                            path_a_items=path_a_items_p,
                            path_a_filters=path_a_kv_p,
                            path_a_unit_type=getattr(metric, "unit_type", None),
                        )
                    )
                    request_metadata[request_idx_primary] = {
                        "metric_id": metric.id,
                        "url_type": "primary",
                        "metric": metric,
                    }

                    # SECONDARY URL
                    secondary_config = per_url_config.get("secondary", {})
                    if isinstance(secondary_config, dict):
                        secondary_dims_list = secondary_config.get("dimensions", [])
                        secondary_filters = secondary_config.get("dimensionFilters", {})
                    else:
                        secondary_dims_list = []
                        secondary_filters = {}

                    path_b_dims_s, path_b_filters_s, path_a_items_s, path_a_kv_s = parse_midas_dimensions(
                        {"dimensions": secondary_dims_list, "dimensionFilters": secondary_filters} if secondary_dims_list else None
                    )

                    request_idx_secondary = len(batch_requests)
                    batch_requests.append(
                        MidasMetricRequest(
                            metricUrl=metric.midas_secondary_url,
                            periods=periods,
                            dimensions=path_b_dims_s,
                            filters=path_b_filters_s,
                            path_a_items=path_a_items_s,
                            path_a_filters=path_a_kv_s,
                            path_a_unit_type=getattr(metric, "unit_type", None),
                        )
                    )
                    request_metadata[request_idx_secondary] = {
                        "metric_id": metric.id,
                        "url_type": "secondary",
                        "metric": metric,
                    }
            else:
                # Single-URL case: use old logic (backward compatible)
                first_m = metrics_list[0]
                raw_dims = getattr(first_m, "midas_dimensions", None)
                path_b_dims, path_b_filters, path_a_items, path_a_kv = parse_midas_dimensions(raw_dims)

                request_idx = len(batch_requests)
                batch_requests.append(
                    MidasMetricRequest(
                        metricUrl=url,
                        periods=periods,
                        dimensions=path_b_dims,
                        filters=path_b_filters,
                        path_a_items=path_a_items,
                        path_a_filters=path_a_kv,
                        path_a_unit_type=getattr(first_m, "unit_type", None),
                    )
                )
                request_metadata[request_idx] = {
                    "metric_id": first_m.id,
                    "url_type": "single",
                    "metric": first_m,
                }

        sid = session_id or http_request.cookies.get("session_id") or http_request.cookies.get("_oauth2_proxy")
        result = await Top40Service.fetch_metrics_batch(batch_requests, sid)

        data = result.get("data", {})
        errors = result.get("errors", {})
        legacy_updates = []
        success_metric_rows = []

        # Build reverse mapping: URL -> request_idx
        url_to_request_idx = {}
        for req_idx, req in enumerate(batch_requests):
            url_to_request_idx[req.metricUrl] = req_idx

        # Track dual-URL results: {metric_id: {period: {primary: data, secondary: data}}}
        dual_url_results = {}
        single_url_data = {}  # url -> period_data for single-URL metrics

        # First pass: Separate dual-URL results from single-URL results
        for url, period_data in data.items():
            if not isinstance(period_data, dict):
                continue

            # Find the request index for this URL
            req_idx = url_to_request_idx.get(url)
            if req_idx is None:
                # Shouldn't happen, but skip if we can't find the request
                continue

            # Check if this is a dual-URL metric result
            if req_idx in request_metadata:
                metadata = request_metadata[req_idx]
                url_type = metadata["url_type"]

                # Only process dual-URL metrics (not single-URL)
                if url_type in ("primary", "secondary"):
                    metric_id = metadata["metric_id"]

                    # Initialize dual-URL tracking for this metric
                    if metric_id not in dual_url_results:
                        dual_url_results[metric_id] = {"metric": metadata["metric"], "periods": {}}

                    # Store period data by URL type
                    for period, pd in period_data.items():
                        if period not in dual_url_results[metric_id]["periods"]:
                            dual_url_results[metric_id]["periods"][period] = {}
                        dual_url_results[metric_id]["periods"][period][url_type] = pd
                    continue  # Skip single-URL processing for this result

            # Single-URL metric - process normally
            single_url_data[url] = period_data

        # Process single-URL metrics (original working code)
        for url, period_data in single_url_data.items():
            baseline_key = cycle.baseline_month if cycle else None
            # Compute lastCompletePeriod dynamically (respecting monthly_refresh_day)
            if cycle:
                # Query monthly_refresh_day configuration
                from app.storage.models import DataCycleConfig
                config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
                monthly_refresh_day = config.monthly_refresh_day if config else 6

                today = datetime.now()
                last_complete = compute_last_complete_period(today, monthly_refresh_day)
            else:
                last_complete = None
            baseline_val = None
            actuals_val = None
            if baseline_key and baseline_key in period_data:
                bl = period_data[baseline_key]
                baseline_val = bl.get("value") or (str(bl["rawValue"]) if bl.get("rawValue") is not None else None)
            if last_complete and last_complete in period_data:
                lc = period_data[last_complete]
                # Path A returns actualFormatted; Path B returns value/rawValue.
                actuals_val = (
                    lc.get("actualFormatted")
                    or lc.get("value")
                    or (str(lc["rawValue"]) if lc.get("rawValue") is not None else None)
                )

            for metric in url_to_metrics.get(url, []):
                legacy_updates.append({"id": metric.id, "baseline": baseline_val, "actuals_jan26": actuals_val})

                # Write each fetched period into top40_success_metrics so that
                # monthlyActuals in the API response stays up to date.
                if cycle:
                    for period, pd in period_data.items():
                        actual_fmt_override = pd.get("actualFormatted")
                        raw_value = pd.get("rawValue")
                        dim_actuals = pd.get("dimensionActuals")  # Path A only

                        # Path A → formatted text; also store actual_value when a
                        # single numeric is available (single-dimension case).
                        if actual_fmt_override is not None:
                            success_metric_rows.append({
                                "initiative_id": metric.initiative_id,
                                "metric_id": metric.id,
                                "reporting_cycle_id": cycle.id,
                                "period": period,
                                "actual_value": float(raw_value) if raw_value is not None else None,
                                "actual_formatted": actual_fmt_override,
                                "dimension_actuals": dim_actuals,
                                "source": "midas",
                            })
                        elif raw_value is not None:
                            try:
                                raw_value = float(raw_value)
                            except (TypeError, ValueError):
                                continue
                            unit_type = getattr(metric, "unit_type", None)
                            success_metric_rows.append({
                                "initiative_id": metric.initiative_id,
                                "metric_id": metric.id,
                                "reporting_cycle_id": cycle.id,
                                "period": period,
                                "actual_value": raw_value,
                                "actual_formatted": format_metric_value(raw_value, unit_type),
                                "dimension_actuals": [],  # Clear any stale Path A dimension data
                                "source": "midas",
                            })

        # Process dual-URL metrics
        for metric_id, result_data in dual_url_results.items():
            metric = result_data["metric"]
            periods_data = result_data["periods"]

            baseline_key = cycle.baseline_month if cycle else None
            # Compute lastCompletePeriod dynamically (respecting monthly_refresh_day)
            if cycle:
                # Already computed above, reuse
                pass  # monthly_refresh_day and last_complete already set
            else:
                last_complete = None

            baseline_val = None
            actuals_val = None

            # Extract baseline and actuals from PRIMARY source for legacy updates
            if baseline_key and baseline_key in periods_data:
                primary_baseline = periods_data[baseline_key].get("primary", {})
                baseline_val = primary_baseline.get("value") or (str(primary_baseline["rawValue"]) if primary_baseline.get("rawValue") is not None else None)

            if last_complete and last_complete in periods_data:
                primary_actuals = periods_data[last_complete].get("primary", {})
                actuals_val = (
                    primary_actuals.get("actualFormatted")
                    or primary_actuals.get("value")
                    or (str(primary_actuals["rawValue"]) if primary_actuals.get("rawValue") is not None else None)
                )

            legacy_updates.append({"id": metric.id, "baseline": baseline_val, "actuals_jan26": actuals_val})

            # Write each period with dual-URL dimension actuals
            if cycle:
                for period, url_data in periods_data.items():
                    primary_data = url_data.get("primary", {})
                    secondary_data = url_data.get("secondary", {})

                    # Use primary for main actual_value/formatted
                    actual_fmt_override = primary_data.get("actualFormatted")
                    raw_value = primary_data.get("rawValue")
                    dim_actuals_primary = primary_data.get("dimensionActuals")

                    # Build dimension_actuals_per_url structure
                    dimension_actuals_per_url = {
                        "primary": dim_actuals_primary,
                        "secondary": secondary_data.get("dimensionActuals"),
                    }

                    # Path A → formatted text
                    if actual_fmt_override is not None:
                        success_metric_rows.append({
                            "initiative_id": metric.initiative_id,
                            "metric_id": metric.id,
                            "reporting_cycle_id": cycle.id,
                            "period": period,
                            "actual_value": float(raw_value) if raw_value is not None else None,
                            "actual_formatted": actual_fmt_override,
                            "dimension_actuals": dim_actuals_primary,  # Primary for backward compat
                            "dimension_actuals_per_url": dimension_actuals_per_url,
                            "source": "midas",
                        })
                    elif raw_value is not None:
                        try:
                            raw_value = float(raw_value)
                        except (TypeError, ValueError):
                            continue
                        unit_type = getattr(metric, "unit_type", None)
                        success_metric_rows.append({
                            "initiative_id": metric.initiative_id,
                            "metric_id": metric.id,
                            "reporting_cycle_id": cycle.id,
                            "period": period,
                            "actual_value": raw_value,
                            "actual_formatted": format_metric_value(raw_value, unit_type),
                            "dimension_actuals": dim_actuals_primary if dim_actuals_primary is not None else [],  # Clear stale Path A data when Path B runs
                            "dimension_actuals_per_url": dimension_actuals_per_url,
                            "source": "midas",
                        })

        refreshed_count = repo.bulk_update_midas_live_data(legacy_updates) if legacy_updates else 0
        success_rows_count = 0
        if success_metric_rows:
            logger.info(f"[Midas Refresh] Upserting {len(success_metric_rows)} success metric rows")
            try:
                success_rows_count = repo.upsert_success_metrics_bulk(success_metric_rows)
                logger.info(f"[Midas Refresh] Successfully upserted {success_rows_count} success metric rows")
            except Exception as e:
                logger.error(f"[Midas Refresh] Failed to upsert success metrics: {e}", exc_info=True)
                raise
        else:
            logger.warning("[Midas Refresh] No success_metric_rows to upsert!")

        _last_manual_refresh_time = now

        logger.info(
            f"[Midas Refresh] Completed successfully: "
            f"user={username}, legacy_refreshed={refreshed_count}, success_metrics_upserted={success_rows_count}, failed={len(errors)}, "
            f"duration={(datetime.utcnow() - now).total_seconds():.2f}s"
        )

        if errors:
            logger.warning(f"[Midas Refresh] Errors encountered: {json.dumps(errors, indent=2)}")

        return {
            "success": True,
            "message": "Midas refresh completed",
            "refreshedCount": refreshed_count,
            "failedCount": len(errors),
            "timestamp": now.isoformat() + "Z",
        }

    except HTTPException as http_exc:
        logger.warning(
            f"[Midas Refresh] HTTP exception: status={http_exc.status_code}, "
            f"detail={http_exc.detail}, user={user_info[0] if user_info else 'unknown'}"
        )
        raise
    except Exception as e:
        logger.error(
            f"[Midas Refresh] Unexpected error: {e}, "
            f"user={user_info[0] if user_info else 'unknown'}",
            exc_info=True
        )
        raise HTTPException(status_code=500, detail=f"Failed to refresh Midas metrics: {str(e)}")


# ==================== Snapshot Endpoints ====================

@router.post("/metrics-snapshots", status_code=201)
async def create_metrics_snapshot(
    body: SnapshotCreateRequest = SnapshotCreateRequest(),  # Default to empty if no body sent
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Manually trigger a point-in-time snapshot.

    Admin only. Sets ``taken_by`` to the requesting user.
    If ``cycleId`` is omitted, uses the active cycle.
    """
    try:
        logger.info(f"[Snapshot] Request received: cycleId={body.cycleId}, user={user_info[0] if user_info else 'unknown'}")
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Only admins can create snapshots")

        repo = Top40Repository(session)

        cycle_id = body.cycleId
        if cycle_id is None:
            cycle = repo.get_active_reporting_cycle()
            if not cycle:
                raise HTTPException(status_code=400, detail="No active reporting cycle found")
            cycle_id = cycle.id

        # Build full snapshot payload
        initiatives = repo.get_all_initiatives(cycle_id=cycle_id)
        initiative_ids = [i.id for i in initiatives]
        actuals_map = repo.get_monthly_actuals_bulk(initiative_ids, cycle_id) if initiative_ids else {}

        snapshot_data = []
        for initiative in initiatives:
            metrics = repo.get_metrics_for_initiative(initiative.id)
            snapshot_data.append(
                format_initiative(
                    initiative,
                    metrics,
                    monthly_actuals_map=actuals_map.get(initiative.id, {}),
                )
            )

        # Determine the period for this snapshot (YYYY-MM format)
        cycle = repo.get_reporting_cycle(cycle_id)
        if cycle:
            # Query monthly_refresh_day configuration
            from app.storage.models import DataCycleConfig
            config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
            monthly_refresh_day = config.monthly_refresh_day if config else 6

            from datetime import datetime
            today = datetime.now()
            snapshot_period = compute_last_complete_period(today, monthly_refresh_day)
        else:
            snapshot_period = None

        snapshot = repo.create_snapshot(
            reporting_cycle_id=cycle_id,
            snapshot_type="manual",
            data={
                "initiatives": snapshot_data,
                "capturedAt": datetime.utcnow().isoformat() + "Z",
                "period": snapshot_period,  # Add period for MoM tracking
            },
            taken_by=username,
        )

        return {
            "id": snapshot.id,
            "reportingCycleId": snapshot.reporting_cycle_id,
            "snapshotType": snapshot.snapshot_type,
            "snapshotDate": str(snapshot.snapshot_date),
            "takenBy": snapshot.taken_by,
            "createdAt": format_updated_at(snapshot.created_at),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating snapshot: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to create snapshot: {str(e)}")


@router.get("/metrics-snapshots")
async def list_metrics_snapshots(
    cycle_id: Optional[int] = Query(None, description="Reporting cycle ID; defaults to active cycle"),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """List snapshots for a cycle (most recent first). Open to all authenticated users."""
    try:
        username, groups = user_info

        repo = Top40Repository(session)
        if cycle_id is None:
            cycle = repo.get_active_reporting_cycle()
            if not cycle:
                raise HTTPException(status_code=400, detail="No active reporting cycle found")
            cycle_id = cycle.id

        snapshots = repo.get_snapshots(cycle_id)
        return {
            "data": [
                {
                    "id": s.id,
                    "reportingCycleId": s.reporting_cycle_id,
                    "snapshotType": s.snapshot_type,
                    "snapshotDate": str(s.snapshot_date),
                    "takenBy": s.taken_by,
                    "createdAt": format_updated_at(s.created_at),
                }
                for s in snapshots
            ]
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing snapshots: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to list snapshots: {str(e)}")


@router.get("/metrics-snapshots/{snapshot_id}")
async def get_metrics_snapshot(
    snapshot_id: int,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """Fetch full JSONB payload for a snapshot. Open to all authenticated users."""
    try:
        username, groups = user_info

        repo = Top40Repository(session)
        snapshot = repo.get_snapshot(snapshot_id)
        if not snapshot:
            raise HTTPException(status_code=404, detail="Snapshot not found")

        return {
            "id": snapshot.id,
            "reportingCycleId": snapshot.reporting_cycle_id,
            "snapshotType": snapshot.snapshot_type,
            "snapshotDate": str(snapshot.snapshot_date),
            "takenBy": snapshot.taken_by,
            "createdAt": format_updated_at(snapshot.created_at),
            "data": snapshot.data,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching snapshot {snapshot_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch snapshot: {str(e)}")


# ==================== Admin Analytics Endpoints ====================

def select_monthly_snapshots(snapshots: List) -> List:
    """
    Select one snapshot per month for MoM trending.

    Selection priority for each month:
    1. Day 28 'end_month' or 'automated' snapshot (preferred)
    2. Latest manual snapshot of that month (fallback)
    3. Any snapshot from that month (last resort)

    Returns list of selected snapshots, one per unique month, sorted by period descending.
    """
    from collections import defaultdict

    # Group snapshots by month (period)
    snapshots_by_month = defaultdict(list)

    for snapshot in snapshots:
        period = snapshot.data.get("period")
        if not period and snapshot.snapshot_date:
            # Derive period from snapshot_date
            period = snapshot.snapshot_date.strftime("%Y-%m")

        if period:
            snapshots_by_month[period].append(snapshot)

    # Select best snapshot for each month
    selected = []

    for period, month_snapshots in snapshots_by_month.items():
        # Priority 1: Day 28 snapshot (end_month or automated)
        day_28_snapshot = next(
            (s for s in month_snapshots
             if s.snapshot_date.day == 28 and s.snapshot_type in ['end_month', 'automated']),
            None
        )

        if day_28_snapshot:
            selected.append(day_28_snapshot)
            logger.debug(f"[MoM] Selected Day 28 snapshot for {period}: {day_28_snapshot.id}")
            continue

        # Priority 2: Latest manual snapshot
        manual_snapshots = [s for s in month_snapshots if s.snapshot_type == 'manual']
        if manual_snapshots:
            latest_manual = max(manual_snapshots, key=lambda s: (s.snapshot_date, s.id))
            selected.append(latest_manual)
            logger.debug(f"[MoM] Selected manual snapshot for {period}: {latest_manual.id} (fallback)")
            continue

        # Priority 3: Any snapshot (latest by date and id)
        if month_snapshots:
            latest = max(month_snapshots, key=lambda s: (s.snapshot_date, s.id))
            selected.append(latest)
            logger.debug(f"[MoM] Selected latest snapshot for {period}: {latest.id} (fallback)")

    # Sort by period descending (most recent first)
    selected.sort(key=lambda s: s.data.get("period", ""), reverse=True)

    logger.info(f"[MoM] Selected {len(selected)} monthly snapshots from {len(snapshots)} total snapshots")
    return selected


@router.get("/admin/mom-stats")
async def get_mom_stats(
    cycle_id: Optional[int] = Query(None),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Month-over-Month health status statistics derived from snapshots.

    Returns one snapshot per month (Day 28 preferred, manual fallback) to ensure
    consistent month-end comparisons across all months.

    Returns counts for each health flag status:
    - achieved: "Achieved" status
    - onTrack: "On Track" status
    - atRisk: "At Risk" status
    - targetMissed: "Target Missed" status (NEW)
    - impactWIP: "Impact WIP" status
    - notLaunched: "Not Launched" status
    - notFilled: Initiatives without a health flag
    - total: Total number of initiatives

    Admin only.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Only admins can view MoM stats")

        repo = Top40Repository(session)
        if cycle_id is None:
            cycle = repo.get_active_reporting_cycle()
            if not cycle:
                raise HTTPException(status_code=400, detail="No active reporting cycle found")
            cycle_id = cycle.id

        all_snapshots = repo.get_snapshots(cycle_id)

        # Select one snapshot per month using Day 28 preference
        snapshots = select_monthly_snapshots(all_snapshots)

        stats_by_snapshot = []

        for snapshot in snapshots:
            initiatives_data = snapshot.data.get("initiatives", [])

            # Derive period from snapshot data or snapshot_date
            period = snapshot.data.get("period")
            if not period and snapshot.snapshot_date:
                # Fallback: derive period from snapshot_date (YYYY-MM format)
                period = snapshot.snapshot_date.strftime("%Y-%m")

            # Initialize counters for specific health flags
            achieved = 0
            on_track = 0
            at_risk = 0
            target_missed = 0
            impact_wip = 0
            not_launched = 0
            not_filled = 0
            total = len(initiatives_data)

            for initiative in initiatives_data:
                flag = initiative.get("impactHealthFlag")

                # Normalize flag: strip emoji prefixes and trim whitespace
                # Some snapshots have "℗ Not Launched" or "✅ On Track" format
                if flag:
                    # Remove leading emoji/special characters and trim
                    flag = re.sub(r'^[\W_]+', '', flag).strip()

                if not flag:
                    not_filled += 1
                elif flag == "Achieved":
                    achieved += 1
                elif flag == "On Track":
                    on_track += 1
                elif flag == "At Risk":
                    at_risk += 1
                elif flag == "Target Missed":
                    target_missed += 1
                elif flag == "Impact WIP":
                    impact_wip += 1
                elif flag == "Not Launched":
                    not_launched += 1
                else:
                    # Any unknown flag counts as not_filled
                    not_filled += 1

            stats_by_snapshot.append({
                "snapshotId": snapshot.id,
                "snapshotType": snapshot.snapshot_type,
                "snapshotDate": str(snapshot.snapshot_date),
                "period": period or "",  # Use derived period or empty string
                "achieved": achieved,
                "onTrack": on_track,
                "atRisk": at_risk,
                "targetMissed": target_missed,
                "impactWIP": impact_wip,
                "notLaunched": not_launched,
                "notFilled": not_filled,
                "total": total,
            })

        return {"cycleId": cycle_id, "data": stats_by_snapshot}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching MoM stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch MoM stats: {str(e)}")


@router.get("/admin/data-progress")
async def get_data_progress(
    cycle_id: Optional[int] = Query(None),
    period: Optional[str] = Query(None, description="'YYYY-MM'; defaults to last_complete_period"),
    group_by: str = Query("pa", description="Group by 'pa' (PST PAs / PMs) or 'tf' (Tech Family)"),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Data progress tracking for initiatives grouped by PST PAs / PMs or Tech Family.

    Returns fill status for impactHealthFlag, impactSummary, data source (live vs manual),
    and last update timestamps.

    Query Parameters:
    - cycle_id: Reporting cycle ID (defaults to active cycle)
    - period: Target period 'YYYY-MM' (defaults to last complete period)
    - group_by: 'pa' (PST PAs / PMs, default) or 'tf' (Tech Family) for grouping level

    Admin only.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Only admins can view data progress")

        # Validate group_by parameter
        if group_by not in ("pa", "tf"):
            raise HTTPException(status_code=400, detail="group_by must be 'pa' or 'tf'")

        repo = Top40Repository(session)

        if cycle_id is None:
            cycle = repo.get_active_reporting_cycle()
            if not cycle:
                raise HTTPException(status_code=400, detail="No active reporting cycle found")
            cycle_id = cycle.id
            if period is None:
                # Query monthly_refresh_day configuration
                from app.storage.models import DataCycleConfig
                config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
                monthly_refresh_day = config.monthly_refresh_day if config else 6

                from datetime import datetime
                today = datetime.now()
                period = compute_last_complete_period(today, monthly_refresh_day)
        elif period is None:
            cycle = repo.get_reporting_cycle(cycle_id)
            if cycle:
                # Query monthly_refresh_day configuration
                from app.storage.models import DataCycleConfig
                config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
                monthly_refresh_day = config.monthly_refresh_day if config else 6

                from datetime import datetime
                today = datetime.now()
                period = compute_last_complete_period(today, monthly_refresh_day)

        initiatives = repo.get_all_initiatives(cycle_id=cycle_id)

        # Get all metrics for these initiatives to compute live/manual counts
        from app.storage.models import Top40Metric, Top40SuccessMetric
        initiative_ids = [i.id for i in initiatives]

        # Query to get metrics with Midas sources
        metrics_by_initiative = {}
        if initiative_ids:
            metrics = session.query(Top40Metric).filter(
                Top40Metric.initiative_id.in_(initiative_ids)
            ).all()
            for metric in metrics:
                if metric.initiative_id not in metrics_by_initiative:
                    metrics_by_initiative[metric.initiative_id] = []
                metrics_by_initiative[metric.initiative_id].append(metric)

        # Query to get success metrics with source info
        success_metrics_by_initiative = {}
        if initiative_ids:
            success_metrics = session.query(Top40SuccessMetric).filter(
                Top40SuccessMetric.initiative_id.in_(initiative_ids)
            ).all()
            for sm in success_metrics:
                if sm.initiative_id not in success_metrics_by_initiative:
                    success_metrics_by_initiative[sm.initiative_id] = []
                success_metrics_by_initiative[sm.initiative_id].append(sm)

        # Helper function to determine if initiative has live data
        def has_live_data(initiative_id: int) -> bool:
            # Check if any metric has Midas URL or has_midas_metric flag
            metrics = metrics_by_initiative.get(initiative_id, [])
            if any(m.midas_metric_url or getattr(m, 'has_midas_metric', False) for m in metrics):
                return True

            # Check if any success metric has source='midas'
            success_metrics = success_metrics_by_initiative.get(initiative_id, [])
            if any(sm.source == 'midas' for sm in success_metrics):
                return True

            return False

        # Get last updated timestamp for an initiative
        def get_last_updated(initiative_id: int, initiative_updated_at) -> Optional[str]:
            from datetime import timezone

            timestamps = []

            # Helper to make timestamp timezone-aware
            def make_aware(dt):
                if dt is None:
                    return None
                # If already aware, return as-is; if naive, assume UTC
                if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
                    return dt.replace(tzinfo=timezone.utc)
                return dt

            # Add initiative timestamp
            if initiative_updated_at:
                timestamps.append(make_aware(initiative_updated_at))

            # Add metric timestamps
            metrics = metrics_by_initiative.get(initiative_id, [])
            for m in metrics:
                if m.updated_at:
                    timestamps.append(make_aware(m.updated_at))

            # Add success metric timestamps
            success_metrics = success_metrics_by_initiative.get(initiative_id, [])
            for sm in success_metrics:
                if sm.updated_at:
                    timestamps.append(make_aware(sm.updated_at))

            if timestamps:
                max_timestamp = max(timestamps)
                # Return ISO format with Z suffix (UTC)
                return max_timestamp.isoformat().replace('+00:00', 'Z')
            return None

        # Aggregate by PST PAs / PMs or Tech Family
        stats: Dict[str, Dict[str, Any]] = {}

        for initiative in initiatives:
            # Determine grouping key
            if group_by == "pa":
                group_key = initiative.pa or "Unassigned"
            else:  # group_by == "tf"
                group_key = initiative.tf_lead or "Unassigned"

            if group_key not in stats:
                stats[group_key] = {
                    "total": 0,
                    "healthFlagFilled": 0,
                    "summaryFilled": 0,
                    "liveFetchCount": 0,
                    "manualUpdateCount": 0,
                    "tfLeads": [],  # Track all Tech Families in this group
                    "lastUpdatedTimestamps": [],
                }

            stats[group_key]["total"] += 1

            if initiative.impact_health_flag:
                stats[group_key]["healthFlagFilled"] += 1
            if initiative.impact_summary:
                stats[group_key]["summaryFilled"] += 1

            # Track live vs manual
            if has_live_data(initiative.id):
                stats[group_key]["liveFetchCount"] += 1
            else:
                stats[group_key]["manualUpdateCount"] += 1

            # Track Tech Families for PA grouping (to pick the most common one)
            if group_by == "pa" and initiative.tf_lead:
                stats[group_key]["tfLeads"].append(initiative.tf_lead)

            # Collect timestamps for this group
            last_updated = get_last_updated(initiative.id, initiative.updated_at)
            if last_updated:
                stats[group_key]["lastUpdatedTimestamps"].append(last_updated)

        # Build response data
        response_data = []
        for group_key, counts in sorted(stats.items()):
            # Find the most recent timestamp in this group
            timestamps = counts.pop("lastUpdatedTimestamps", [])
            last_updated = max(timestamps) if timestamps else None

            # For PA grouping, pick the most common Tech Family (or first if all unique)
            tf_leads = counts.pop("tfLeads", [])
            tf_lead_for_pa = None
            if group_by == "pa" and tf_leads:
                # Count occurrences of each Tech Family
                from collections import Counter
                tf_lead_counts = Counter(tf_leads)
                tf_lead_for_pa = tf_lead_counts.most_common(1)[0][0]

            entry = {
                "pa": group_key if group_by == "pa" else None,
                "tfLead": group_key if group_by == "tf" else tf_lead_for_pa,
                "totalInitiatives": counts["total"],
                "healthFlagFilled": counts["healthFlagFilled"],
                "summaryFilled": counts["summaryFilled"],
                "liveFetchCount": counts["liveFetchCount"],
                "manualUpdateCount": counts["manualUpdateCount"],
                "lastUpdated": last_updated,
            }
            response_data.append(entry)

        # Add deadline context for frontend display
        deadline_context = None
        try:
            config = repo.get_notification_config()
            if config:
                from datetime import datetime
                today = datetime.now()
                current_day = today.day
                deadline_day = config.deadline_day
                days_until = deadline_day - current_day
                is_overdue = current_day > deadline_day

                if is_overdue:
                    status = "overdue"
                elif 0 < days_until <= 7:
                    status = "approaching"
                else:
                    status = "on_track"

                deadline_context = {
                    "deadlineDay": deadline_day,
                    "currentDay": current_day,
                    "status": status,
                    "daysUntilDeadline": days_until,
                }
        except Exception as e:
            logger.warning(f"Failed to load deadline context: {e}")
            # Continue without deadline context if it fails

        return {
            "cycleId": cycle_id,
            "period": period,
            "deadline": deadline_context,
            "data": response_data,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching data progress: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch data progress: {str(e)}")


@router.post("/admin/send-reminders")
async def send_batch_reminders(
    request: SendRemindersRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Send consolidated Slack reminder for selected initiatives.

    Sends ONE channel message listing all incomplete initiatives.
    Admin only.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Admin only")

        repo = Top40Repository(session)

        # Get notification config
        config = repo.get_notification_config()
        if not config or not config.slack_enabled:
            raise HTTPException(status_code=400, detail="Slack integration not enabled")

        # Check reminder channel is configured
        if not config.slack_reminder_channel_id:
            raise HTTPException(status_code=400, detail="Slack reminder channel not configured")

        # Get cycle info
        cycle = repo.get_reporting_cycle(request.cycleId)
        if not cycle:
            raise HTTPException(status_code=404, detail="Cycle not found")

        # Get notification config for deadline_day
        config = repo.get_notification_config()
        deadline_day = config.deadline_day if config else 1

        # Calculate the target reporting period based on monthly_refresh_day
        # Logic:
        # - Before refresh_day in current month: check 2 months back
        # - On/after refresh_day in current month: check previous month (month-1)
        # Example with refresh_day = 6 (6th April is when we start reporting March):
        #   - Apr 1-5: still reporting Feb 2026 (2 months back from April)
        #   - Apr 6+: now reporting Mar 2026 (1 month back from April)
        from datetime import datetime, date
        from dateutil.relativedelta import relativedelta

        today = date.today()
        monthly_refresh_day = config.monthly_refresh_day if config else 1

        # Determine if we've passed the refresh day this month
        refresh_day_this_month = date(today.year, today.month, min(monthly_refresh_day, 28))

        if today >= refresh_day_this_month:
            # On or after refresh day: check previous month (month-1)
            target_month = today - relativedelta(months=1)
            target_period = target_month.strftime("%Y-%m")
        else:
            # Before refresh day: check 2 months back
            target_month = today - relativedelta(months=2)
            target_period = target_month.strftime("%Y-%m")

        # Get initiatives
        initiatives = repo.get_initiatives_by_ids(request.initiativeIds, request.cycleId)

        # Build initiative list with missing items
        initiative_data = []
        for init in initiatives:
            missing = []
            if not init.impact_health_flag or init.impact_health_flag == "Not Filled":
                missing.append("Impact Health Flag")
            if not init.impact_summary or init.impact_summary.strip() == "":
                missing.append("Impact Summary")

            # Check for missing actuals - all metrics must have actuals for the deadline period
            metrics = repo.get_metrics_for_initiative(init.id)
            if metrics:
                from app.storage.models import Top40SuccessMetric
                missing_actuals_metrics = []

                # Check each metric for actuals in the specific deadline period
                for metric in metrics:
                    # Query for actuals in the specific period (based on deadline_day)
                    actuals_record = session.query(Top40SuccessMetric).filter(
                        Top40SuccessMetric.metric_id == metric.id,
                        Top40SuccessMetric.initiative_id == init.id,
                        Top40SuccessMetric.period == target_period
                    ).first()

                    # Metric is missing actuals if:
                    # 1. No record exists for this period, OR
                    # 2. Record exists but actual_value is NULL
                    if not actuals_record or actuals_record.actual_value is None:
                        missing_actuals_metrics.append(metric.metric_name)

                if missing_actuals_metrics:
                    missing.append("Actuals")

            if missing:  # Include all initiatives with missing items
                initiative_data.append({
                    "id": init.id,
                    "name": init.initiative,
                    "pa_email": init.pa_email or "",
                    "tf_lead": init.tf_lead or "",
                    "missing_items": missing
                })

        if not initiative_data:
            return {
                "success": True,
                "sent": 0,
                "failed": 0,
                "channelName": None,
                "message": "No incomplete initiatives found"
            }

        # Send consolidated Slack message
        slack_service = TopXSlackService()
        channel_id = request.channel or config.slack_reminder_channel_id

        # Calculate days remaining until deadline
        deadline_date_obj = date(today.year, today.month, config.deadline_day)
        if today > deadline_date_obj:
            # Already past deadline this month, calculate for next month
            next_month = today + relativedelta(months=1)
            deadline_date_obj = date(next_month.year, next_month.month, config.deadline_day)
        days_remaining = (deadline_date_obj - today).days

        # Format deadline date for display (e.g., "February 2026 Data Reminder")
        from app.apps.non_chat.top40.service import format_deadline_date
        deadline_date = format_deadline_date(config.deadline_day, cycle)

        result = await slack_service.send_reminder_with_initiatives(
            channel=channel_id,
            template=config.slack_template_reminder,
            cycle_name=cycle.name,
            deadline_date=deadline_date,
            initiatives=initiative_data,
            days_remaining=days_remaining,
            deadline_day=config.deadline_day,
            triggered_by=username
        )

        if not result.get("ok"):
            logger.error(f"Failed to send Slack notification: {result.get('error')}")
            raise HTTPException(status_code=500, detail=f"Slack error: {result.get('error')}")

        # Get channel name for better UX (channel ID -> #channel-name)
        channel_name = result.get("channel") or channel_id
        if channel_name.startswith("C"):
            # If it's a channel ID, format as #channel for display
            channel_name = f"#{channel_id}"

        return {
            "success": True,
            "sent": len(initiative_data),
            "failed": 0,
            "channelName": channel_name
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sending batch reminders: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/admin/send-snapshot-notification")
async def send_snapshot_notification(
    request: SendSnapshotNotificationRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Send Slack notification when a snapshot is published.

    Sends notification to admin channel with snapshot statistics.
    Admin only.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Admin only")

        repo = Top40Repository(session)

        # Get notification config
        config = repo.get_notification_config()
        if not config or not config.slack_enabled:
            raise HTTPException(status_code=400, detail="Slack integration not enabled")

        # Check admin channel is configured
        if not config.slack_admin_channel_id:
            raise HTTPException(status_code=400, detail="Slack admin channel not configured")

        # Get snapshot
        snapshot = repo.get_snapshot(request.snapshotId)
        if not snapshot:
            raise HTTPException(status_code=404, detail="Snapshot not found")

        # Get cycle
        cycle = repo.get_reporting_cycle(request.cycleId)
        if not cycle:
            raise HTTPException(status_code=404, detail="Cycle not found")

        # Get initiatives for this cycle to calculate statistics
        initiatives = repo.get_all_initiatives(request.cycleId)

        # Calculate statistics
        total_initiatives = len(initiatives)
        completed_count = sum(
            1 for init in initiatives
            if init.impact_health_flag and init.impact_health_flag != "Not Filled"
            and init.impact_summary and init.impact_summary.strip() != ""
        )
        incomplete_count = total_initiatives - completed_count
        completion_rate = f"{(completed_count / total_initiatives * 100):.1f}" if total_initiatives > 0 else "0.0"

        # Format published time
        from datetime import datetime
        import pytz
        sgt = pytz.timezone('Asia/Singapore')
        published_dt = snapshot.created_at.replace(tzinfo=pytz.utc).astimezone(sgt)
        published_time = published_dt.strftime("%b %d, %Y at %I:%M %p")

        # Format period (from snapshot data or cycle)
        period = snapshot.data.get("period", "") if snapshot.data else ""
        if not period and cycle:
            # Fallback to current month in YYYY-MM format
            period = datetime.now().strftime("%Y-%m")

        # Build Slack link to snapshot page
        from app.core.config import app_config
        base_url = app_config.frontend_url or "https://omniagent-web.example.dev"
        snapshot_url = f"{base_url}/topx-impact-scorecard?snapshot={request.snapshotId}"
        view_snapshot_link = f"<{snapshot_url}|View Snapshot>"

        # Send notification
        slack_service = TopXSlackService()
        template = config.slack_template_snapshot or (
            ":chart_with_upwards_trend: *Top40 Snapshot Published*\n\n"
            "*Cycle:* {{cycleName}}\n"
            "*Period:* {{period}}\n"
            "*Published At:* {{publishedTime}}\n\n"
            "*Summary:*\n"
            "• Total Initiatives: {{totalInitiatives}}\n"
            "• Completed: {{completedCount}} ({{completionRate}}%)\n"
            "• Incomplete: {{incompleteCount}}\n\n"
            "{{viewSnapshotLink}}"
        )

        result = await slack_service.send_snapshot_notification(
            channel=config.slack_admin_channel_id,
            template=template,
            cycle_name=cycle.name,
            period=period,
            published_time=published_time,
            total_initiatives=total_initiatives,
            completed_count=completed_count,
            completion_rate=completion_rate,
            incomplete_count=incomplete_count,
            view_snapshot_link=view_snapshot_link,
        )

        if not result.get("ok"):
            logger.error(f"Failed to send snapshot notification: {result.get('error')}")
            raise HTTPException(status_code=500, detail=f"Slack error: {result.get('error')}")

        # Get channel name for better UX
        channel_name = result.get("channel") or config.slack_admin_channel_id
        if channel_name.startswith("C"):
            channel_name = f"#{channel_name}"

        return {
            "success": True,
            "channelName": channel_name
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sending snapshot notification: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/admin/slack-status")
async def get_slack_status(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Check Slack integration status and configuration.
    Admin only.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Admin only")

        repo = Top40Repository(session)
        config = repo.get_notification_config()

        if not config:
            return {
                "configured": False,
                "error": "No notification config found"
            }

        # Test Slack connection
        slack_service = TopXSlackService()
        connection_test = await slack_service.test_connection()

        return {
            "configured": True,
            "slack_enabled": config.slack_enabled,
            "slack_admin_channel_id": config.slack_admin_channel_id,
            "slack_reminder_channel_id": config.slack_reminder_channel_id,
            "connection_ok": connection_test.get("ok", False),
            "bot_user": connection_test.get("user", "unknown") if connection_test.get("ok") else None,
            "connection_error": connection_test.get("error") if not connection_test.get("ok") else None,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking Slack status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/admin/initiatives/{initiative_id}/pa-email")
async def update_pa_email(
    initiative_id: int,
    pa_email: str,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update PA email for an initiative.
    Admin only.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Admin only")

        repo = Top40Repository(session)
        success = repo.update_initiative_pa_email(initiative_id, pa_email)

        if not success:
            raise HTTPException(status_code=404, detail="Initiative not found")

        return {
            "success": True,
            "initiative_id": initiative_id,
            "pa_email": pa_email
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating PA email: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== CSV Import Endpoint ====================

@router.post("/admin/import-csv")
async def import_csv_data(
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Import Top40 initiatives from CSV.

    Admin only. Associates imported initiatives with the active reporting cycle.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Only admins can import CSV data")

        logger.info(f"Importing CSV data by user: {username}")

        contents = await file.read()
        csv_data = io.StringIO(contents.decode("utf-8"))
        reader = csv.DictReader(csv_data)

        repo = Top40Repository(session)
        cycle = repo.get_active_reporting_cycle()
        active_cycle_id = cycle.id if cycle else None

        imported_count = 0
        skipped_count = 0

        for row in reader:
            try:
                if not row.get("1. ID") or row.get("1. ID").strip() in ("", "1. ID"):
                    continue

                initiative = repo.create_initiative(
                    initiative=row.get("Initiatives", "").strip(),
                    tf_lead=row.get("TF Lead", "").strip() or None,
                    spillover=row.get("Spillover", "").strip() or None,
                    initiative_phase=row.get("Initiative Phase", "").strip() or None,
                    pm=row.get("PM", "").strip() or None,
                    pa=row.get("PA", "").strip() or None,
                    impact_health_flag=row.get("Impact Health \nFlag [Jan'26]", "").strip() or None,
                    impact_summary=row.get("Impact Summary [Jan'26]", "").strip() or None,
                    reporting_cycle_id=active_cycle_id,
                    created_by=username,
                )

                metric_name = row.get("Success metric(s) (P0)", "").strip()
                if metric_name:
                    repo.create_metric(
                        initiative_id=initiative.id,
                        metric_name=metric_name,
                        baseline=row.get("Baseline [Dec 2025]\n", "").strip() or None,
                        target=row.get("Target(s) - realistic\n", "").strip() or None,
                        expected_jan26=row.get("Expected \nJan'26", "").strip() or None,
                        actuals_jan26=row.get("Actuals \nJan'26", "").strip() or None,
                        midas_metric_url=row.get("Midas Metric URL", "").strip() or None,
                        midas_metric_id=Top40Service.extract_metric_id_from_url(
                            row.get("Midas Metric URL", "").strip()
                        ),
                        display_order=0,
                        reporting_cycle_id=active_cycle_id,
                    )

                imported_count += 1

            except Exception as row_err:
                logger.warning(f"Failed to import row: {row_err}")
                skipped_count += 1
                continue

        return {
            "success": True,
            "imported": imported_count,
            "skipped": skipped_count,
            "message": f"Imported {imported_count} initiatives, skipped {skipped_count}",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error importing CSV: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to import CSV: {str(e)}")


# ==================== Notification/Deadline Configuration Endpoints ====================


@router.get("/admin/notification-config", response_model=NotificationConfigResponse)
async def get_notification_config(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Get the current notification/deadline configuration.

    Requires admin role. Returns the single-row configuration for reporting deadlines.
    """
    try:
        username, groups = user_info

        # Check admin permissions
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        logger.info(f"Fetching notification config for user: {username}")

        repo = Top40Repository(session)
        config = repo.get_notification_config()

        if not config:
            # Return default configuration if not found
            return NotificationConfigResponse(
                id=1,
                monthlyRefreshDay=6,
                deadlineDay=14,
                reminders=ReminderConfig(
                    days7=True,
                    days3=True,
                    days1=True,
                    dayOf=True,
                ),
                slackEnabled=False,
                slackAdminChannelId=None,
                slackReminderChannelId=None,
                updatedAt=None,
                updatedBy=None,
            )

        return NotificationConfigResponse(
            id=config.id,
            monthlyRefreshDay=config.monthly_refresh_day,
            deadlineDay=config.deadline_day,
            reminders=ReminderConfig(
                days7=config.reminder_days_7,
                days3=config.reminder_days_3,
                days1=config.reminder_days_1,
                dayOf=config.reminder_day_of,
            ),
            slackEnabled=config.slack_enabled,
            slackAdminChannelId=config.slack_admin_channel_id,
            slackReminderChannelId=config.slack_reminder_channel_id,
            updatedAt=config.updated_at.isoformat() + "Z" if config.updated_at else None,
            updatedBy=config.updated_by,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching notification config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch notification configuration: {str(e)}")


@router.put("/admin/notification-config", response_model=NotificationConfigResponse)
async def update_notification_config(
    request: NotificationConfigUpdate,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update the notification/deadline configuration.

    Requires admin role. Validates that deadline_day is between 1-28.
    """
    try:
        username, groups = user_info

        # Check admin permissions
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        # Validate days
        if not (1 <= request.monthlyRefreshDay <= 28):
            raise HTTPException(
                status_code=400,
                detail="Invalid monthly refresh day. Must be between 1 and 28.",
            )
        if not (1 <= request.deadlineDay <= 28):
            raise HTTPException(
                status_code=400,
                detail="Invalid deadline day. Must be between 1 and 28.",
            )
        if request.deadlineDay <= request.monthlyRefreshDay:
            raise HTTPException(
                status_code=400,
                detail=f"Deadline day ({request.deadlineDay}) must be greater than monthly refresh day ({request.monthlyRefreshDay}).",
            )

        logger.info(f"Updating notification config by user: {username} (refresh_day={request.monthlyRefreshDay}, deadline_day={request.deadlineDay})")

        repo = Top40Repository(session)
        config = repo.update_notification_config(
            monthly_refresh_day=request.monthlyRefreshDay,
            deadline_day=request.deadlineDay,
            reminder_days_7=request.reminders.days7,
            reminder_days_3=request.reminders.days3,
            reminder_days_1=request.reminders.days1,
            reminder_day_of=request.reminders.dayOf,
            updated_by=username,
            slack_enabled=request.slackEnabled,
            slack_admin_channel_id=request.slackAdminChannelId,
            slack_reminder_channel_id=request.slackReminderChannelId,
        )

        return NotificationConfigResponse(
            id=config.id,
            monthlyRefreshDay=config.monthly_refresh_day,
            deadlineDay=config.deadline_day,
            reminders=ReminderConfig(
                days7=config.reminder_days_7,
                days3=config.reminder_days_3,
                days1=config.reminder_days_1,
                dayOf=config.reminder_day_of,
            ),
            slackEnabled=config.slack_enabled,
            slackAdminChannelId=config.slack_admin_channel_id,
            slackReminderChannelId=config.slack_reminder_channel_id,
            updatedAt=config.updated_at.isoformat() + "Z" if config.updated_at else None,
            updatedBy=config.updated_by,
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating notification config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update notification configuration: {str(e)}")


@router.get("/admin/notification-templates", response_model=NotificationTemplatesResponse)
async def get_notification_templates(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Get all Slack notification templates with available variables.

    Requires admin role. Returns template content and metadata for the reminder
    and snapshot templates stored in topx_notification_config.
    """
    try:
        username, groups = user_info

        # Check admin permissions
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        logger.info(f"Fetching notification templates for user: {username}")

        repo = Top40Repository(session)
        config = repo.get_notification_config()

        if not config:
            raise HTTPException(status_code=404, detail="Notification config not found")

        # Define templates with their metadata
        templates = [
            NotificationTemplate(
                templateType="slack_template_reminder",
                templateContent=config.slack_template_reminder or "",
                availableVariables=[
                    "cycle_name",
                    "deadline_date",
                    "days_remaining",
                    "initiative_count",
                    "initiative_list",
                    "tracker_link"
                ],
                description="Template for deadline reminder messages sent to Slack. Use {variable} for placeholders."
            ),
            NotificationTemplate(
                templateType="slack_template_snapshot",
                templateContent=config.slack_template_snapshot or "",
                availableVariables=[
                    "cycleName",
                    "period",
                    "publishedTime",
                    "totalInitiatives",
                    "completedCount",
                    "completionRate",
                    "incompleteCount",
                    "viewSnapshotLink"
                ],
                description="Template for snapshot published notifications. Use {{variable}} (double braces) for placeholders."
            ),
        ]

        return NotificationTemplatesResponse(templates=templates)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching notification templates: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch notification templates: {str(e)}")


@router.put("/admin/notification-templates")
async def update_notification_template(
    request: UpdateTemplateRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update a specific notification template.

    Requires admin role. Updates the template content in topx_notification_config table.
    """
    try:
        username, groups = user_info

        # Check admin permissions
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        logger.info(f"Updating template {request.templateType} for user: {username}")

        # Validate template type
        valid_types = ["slack_template_reminder", "slack_template_snapshot"]
        if request.templateType not in valid_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid template type. Must be one of: {', '.join(valid_types)}"
            )

        # Update the template in database
        from app.storage.models import NotificationConfig
        config = session.query(NotificationConfig).filter(NotificationConfig.id == 1).first()

        if not config:
            raise HTTPException(status_code=404, detail="Notification config not found")

        # Update the specific template field
        if request.templateType == "slack_template_reminder":
            config.slack_template_reminder = request.templateContent
        elif request.templateType == "slack_template_snapshot":
            config.slack_template_snapshot = request.templateContent

        config.updated_by = username
        from datetime import datetime
        config.updated_at = datetime.now()

        session.commit()
        session.refresh(config)

        logger.info(f"✅ Template {request.templateType} updated successfully by {username}")

        return {
            "success": True,
            "message": f"Template {request.templateType} updated successfully",
            "templateType": request.templateType,
            "updatedBy": username
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating notification template: {e}", exc_info=True)
        session.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update template: {str(e)}")


@router.put("/admin/notification-templates/{template_type}")
async def update_notification_template_by_type(
    template_type: str,
    request: UpdateTemplateContentRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update a specific notification template by type (path-param variant).

    Called by the frontend as PUT /api/top40/admin/notification-templates/{template_type}
    with body { templateContent: "..." }.

    Requires admin role. Updates the template content in topx_notification_config table.
    """
    try:
        username, groups = user_info

        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        logger.info(f"Updating template {template_type} for user: {username}")

        valid_types = ["slack_template_reminder", "slack_template_snapshot"]
        if template_type not in valid_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid template type. Must be one of: {', '.join(valid_types)}"
            )

        from app.storage.models import NotificationConfig
        config = session.query(NotificationConfig).filter(NotificationConfig.id == 1).first()

        if not config:
            raise HTTPException(status_code=404, detail="Notification config not found")

        if template_type == "slack_template_reminder":
            config.slack_template_reminder = request.templateContent
        elif template_type == "slack_template_snapshot":
            config.slack_template_snapshot = request.templateContent

        config.updated_by = username
        from datetime import datetime
        config.updated_at = datetime.now()

        session.commit()
        session.refresh(config)

        logger.info(f"✅ Template {template_type} updated successfully by {username}")

        return {
            "success": True,
            "message": f"Template {template_type} updated successfully",
            "templateType": template_type,
            "updatedBy": username
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating notification template: {e}", exc_info=True)
        session.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update template: {str(e)}")


@router.get("/admin/deadline-status", response_model=DeadlineStatusResponse)
async def get_deadline_status(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Calculate the current deadline status.

    Requires admin role. Returns status (on_track/approaching/overdue), days until deadline,
    and boolean flags for frontend rendering.
    """
    try:
        username, groups = user_info

        # Check admin permissions
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        logger.info(f"Calculating deadline status for user: {username}")

        repo = Top40Repository(session)
        config = repo.get_notification_config()

        # Use default deadline if config not found
        deadline_day = config.deadline_day if config else 13

        # Calculate status based on current date
        from datetime import datetime
        today = datetime.now()
        current_day = today.day

        # Calculate deadline date for current month
        deadline_date = datetime(today.year, today.month, deadline_day)

        days_until = deadline_day - current_day
        is_overdue = current_day > deadline_day
        is_approaching = 0 < days_until <= 7

        if is_overdue:
            status = "overdue"
        elif is_approaching:
            status = "approaching"
        else:
            status = "on_track"

        return DeadlineStatusResponse(
            deadlineDay=deadline_day,
            currentDay=current_day,
            status=status,
            daysUntilDeadline=days_until,
            nextDeadlineDate=deadline_date.isoformat() + "Z",
            isApproaching=is_approaching,
            isOverdue=is_overdue,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error calculating deadline status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to calculate deadline status: {str(e)}")


# ==================== Data Cycle Configuration Endpoints ====================


@router.get("/admin/data-cycle-config", response_model=DataCycleConfigResponse)
async def get_data_cycle_config(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Get the current data cycle configuration.

    Requires admin role. Returns configuration for monthly data cycle including
    clearing day, entry window, and deadline.
    """
    try:
        username, groups = user_info

        # Check admin permissions
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        logger.info(f"Fetching data cycle config for user: {username}")

        repo = Top40Repository(session)
        config = repo.get_data_cycle_config()

        if not config:
            # Return default configuration if not found
            return DataCycleConfigResponse(
                id=1,
                monthlyRefreshDay=6,
                deadlineDay=14,
                updatedAt=None,
                updatedBy=None,
            )

        return DataCycleConfigResponse(
            id=config.id,
            monthlyRefreshDay=config.monthly_refresh_day,
            deadlineDay=config.deadline_day,
            updatedAt=config.updated_at.isoformat() + "Z" if config.updated_at else None,
            updatedBy=config.updated_by,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching data cycle config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch data cycle configuration: {str(e)}")


@router.put("/admin/data-cycle-config", response_model=DataCycleConfigResponse)
async def update_data_cycle_config(
    request: DataCycleConfigUpdate,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Update the data cycle configuration (simplified 2-field design).

    Requires admin role. Validates constraints:
    - All days must be 1-28
    - deadline_day > monthly_refresh_day
    """
    try:
        username, groups = user_info

        # Check admin permissions
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        logger.info(
            f"Updating data cycle config by user: {username} "
            f"(refresh_day={request.monthlyRefreshDay}, deadline={request.deadlineDay})"
        )

        repo = Top40Repository(session)
        config = repo.update_data_cycle_config(
            monthly_refresh_day=request.monthlyRefreshDay,
            deadline_day=request.deadlineDay,
            updated_by=username,
        )

        return DataCycleConfigResponse(
            id=config.id,
            monthlyRefreshDay=config.monthly_refresh_day,
            deadlineDay=config.deadline_day,
            updatedAt=config.updated_at.isoformat() + "Z" if config.updated_at else None,
            updatedBy=config.updated_by,
        )

    except HTTPException:
        raise
    except ValueError as e:
        # Validation errors from repository
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating data cycle config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update data cycle configuration: {str(e)}")


@router.get("/admin/cycle-stage", response_model=CycleStageResponse)
async def get_cycle_stage(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Calculate the current stage in the monthly data cycle.

    Requires admin role. Returns the current stage (sustain, clearing, entry_window,
    approaching_deadline, post_deadline) based on current day and configuration.
    """
    try:
        username, groups = user_info

        # Check admin permissions
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = TOP40_ADMIN_GROUP in groups

        if not (is_superadmin or is_admin):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions. Admin role required.",
            )

        logger.info(f"Calculating cycle stage for user: {username}")

        repo = Top40Repository(session)
        config = repo.get_data_cycle_config()

        # Use default values if config not found
        monthly_refresh_day = config.monthly_refresh_day if config else 6
        deadline_day = config.deadline_day if config else 14

        # Entry window is automatically: monthly_refresh_day to (deadline_day - 1)
        entry_window_end = deadline_day - 1

        # Calculate stage based on current date
        from datetime import datetime
        today = datetime.now()
        current_day = today.day

        # Determine stage and labels
        if 1 <= current_day < monthly_refresh_day:
            stage = "sustain"
            stage_label = "Sustaining Previous Month Data"
            description = f"Data from previous month is visible. Clearing scheduled for day {monthly_refresh_day}."
        elif current_day == monthly_refresh_day:
            stage = "clearing"
            stage_label = "Data Clearing Day"
            description = "Health Flags, Summaries, and manual actuals are being cleared today. Entry window opens today."
        elif monthly_refresh_day < current_day <= entry_window_end:
            stage = "entry_window"
            stage_label = f"Data Entry Window (Day {monthly_refresh_day}–{entry_window_end})"
            description = f"PAs should complete updates by day {deadline_day}."
        elif current_day < deadline_day:
            # After entry window but before deadline
            days_until = deadline_day - current_day
            if days_until <= 7:
                stage = "approaching_deadline"
                stage_label = f"Deadline Approaching ({days_until} days)"
                description = f"Deadline is on day {deadline_day}."
            else:
                stage = "outside_window"
                stage_label = "Outside Entry Window"
                description = f"Next entry window opens on day {monthly_refresh_day} next month."
        else:  # current_day >= deadline_day
            stage = "post_deadline"
            stage_label = "Post-Deadline"
            description = "Follow up with incomplete PAs/Tech Families in the Compliance tab."

        days_until_deadline = deadline_day - current_day
        is_overdue = current_day > deadline_day

        return CycleStageResponse(
            currentDay=current_day,
            monthlyRefreshDay=monthly_refresh_day,
            deadlineDay=deadline_day,
            stage=stage,
            stageLabel=stage_label,
            description=description,
            daysUntilDeadline=days_until_deadline,
            isOverdue=is_overdue,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error calculating cycle stage: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to calculate cycle stage: {str(e)}")


@router.get("/admin/monthly-refresh-status")
async def get_monthly_refresh_status(
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Check status of automated monthly refresh.

    Returns:
    - Whether today is Refresh Day
    - Whether Day-1 snapshot exists (safety check status)
    - Last refresh date
    - Whether manual intervention is needed

    Admin only.
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Admin only")

        logger.info(f"[TopX] Checking monthly refresh status for user: {username}")

        repo = Top40Repository(session)
        cycle = repo.get_active_reporting_cycle()

        if not cycle:
            return {
                "status": "no_active_cycle",
                "message": "No active reporting cycle found"
            }

        # Get refresh day from config
        config = repo.get_notification_config()
        refresh_day = config.monthly_refresh_day if config else 6

        import pytz as _pytz
        from datetime import datetime, timedelta
        _sgt = _pytz.timezone('Asia/Singapore')
        today = datetime.now(_sgt)
        current_day = today.day
        is_refresh_day = (current_day == refresh_day)

        # Check if Day-1 snapshot exists (use SGT to match snapshot_date storage)
        yesterday = (today - timedelta(days=1)).date()
        yesterday_day = yesterday.day
        yesterday_month = yesterday.month
        yesterday_year = yesterday.year

        snapshots = repo.get_snapshots(cycle.id)
        yesterday_snapshot = next(
            (s for s in snapshots
             if s.snapshot_date.day == yesterday_day
             and s.snapshot_date.month == yesterday_month
             and s.snapshot_date.year == yesterday_year
             and s.taken_by is None),
            None
        )

        # Check if any manual snapshot exists for yesterday (fallback)
        manual_yesterday_snapshot = next(
            (s for s in snapshots
             if s.snapshot_date.day == yesterday_day
             and s.snapshot_date.month == yesterday_month
             and s.snapshot_date.year == yesterday_year
             and s.taken_by is not None),
            None
        )

        has_safety_snapshot = yesterday_snapshot is not None
        has_manual_snapshot = manual_yesterday_snapshot is not None

        # Determine if manual intervention needed
        needs_manual_intervention = is_refresh_day and not has_safety_snapshot

        return {
            "status": "healthy" if not needs_manual_intervention else "blocked",
            "currentDay": current_day,
            "refreshDay": refresh_day,
            "isRefreshDay": is_refresh_day,
            "yesterdayDay": yesterday_day,
            "hasAutomatedSnapshot": has_safety_snapshot,
            "automatedSnapshotId": yesterday_snapshot.id if yesterday_snapshot else None,
            "hasManualSnapshot": has_manual_snapshot,
            "manualSnapshotId": manual_yesterday_snapshot.id if manual_yesterday_snapshot else None,
            "needsManualIntervention": needs_manual_intervention,
            "message": "Automated monthly refresh blocked - no Day-1 snapshot" if needs_manual_intervention else "Ready for automated refresh" if is_refresh_day else "Not Refresh Day",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TopX] Error checking monthly refresh status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/admin/emergency-monthly-refresh")
async def emergency_monthly_refresh(
    take_snapshot_first: bool = True,
    force_without_snapshot: bool = False,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Emergency manual override for monthly refresh.

    This endpoint allows admins to manually trigger the monthly data clearing
    when the automated process is blocked (e.g., missing Day-1 snapshot).

    Options:
    - take_snapshot_first=true (default): Takes snapshot before clearing (safe)
    - force_without_snapshot=true: Clears without snapshot (DANGEROUS, requires explicit confirmation)

    Admin only. Use only when automated monthly refresh fails.

    Returns:
    - snapshotCreated: Whether snapshot was created
    - snapshotId: ID of snapshot (if created)
    - cleared: Whether health flags/summaries were cleared
    - clearedCount: Number of initiatives cleared
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(status_code=403, detail="Admin only")

        logger.info(
            f"[TopX] Emergency monthly refresh triggered by user: {username} "
            f"(take_snapshot_first={take_snapshot_first}, force_without_snapshot={force_without_snapshot})"
        )

        repo = Top40Repository(session)
        cycle = repo.get_active_reporting_cycle()

        if not cycle:
            raise HTTPException(status_code=400, detail="No active reporting cycle found")

        cycle_id = cycle.id
        result = {
            "snapshotCreated": False,
            "snapshotId": None,
            "cleared": False,
            "clearedCount": 0,
        }

        # Option 1: Take snapshot first (safe)
        if take_snapshot_first:
            logger.info("[TopX] Taking manual snapshot before clearing data")

            # Build snapshot data
            initiatives = repo.get_all_initiatives(cycle_id=cycle_id)
            initiative_ids = [i.id for i in initiatives]
            actuals_map = repo.get_monthly_actuals_bulk(initiative_ids, cycle_id) if initiative_ids else {}

            snapshot_data = []
            for initiative in initiatives:
                metrics = repo.get_metrics_for_initiative(initiative.id)
                snapshot_data.append(
                    format_initiative(
                        initiative,
                        metrics,
                        monthly_actuals_map=actuals_map.get(initiative.id, {}),
                    )
                )

            if cycle:
                # Query monthly_refresh_day configuration
                from app.storage.models import DataCycleConfig
                config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
                monthly_refresh_day = config.monthly_refresh_day if config else 6

                from datetime import datetime
                today = datetime.now()
                snapshot_period = compute_last_complete_period(today, monthly_refresh_day)
            else:
                snapshot_period = None

            # Create manual snapshot
            snapshot = repo.create_snapshot(
                reporting_cycle_id=cycle_id,
                snapshot_type="manual_emergency",
                data={
                    "initiatives": snapshot_data,
                    "capturedAt": datetime.utcnow().isoformat() + "Z",
                    "period": snapshot_period,
                    "reason": "Emergency manual snapshot before monthly refresh",
                },
                taken_by=username,
            )

            logger.info(f"[TopX] Emergency snapshot created: id={snapshot.id}")
            result["snapshotCreated"] = True
            result["snapshotId"] = snapshot.id

        # Option 2: Force without snapshot (dangerous)
        elif not force_without_snapshot:
            raise HTTPException(
                status_code=400,
                detail="Either take_snapshot_first must be true OR force_without_snapshot must be explicitly true"
            )

        # Clear health flags and summaries
        logger.info("[TopX] Clearing Impact Health Flags and Summaries (manual override)")
        cleared_count = repo.reset_initiative_health_flags(cycle_id)

        logger.info(
            f"[TopX] ✅ Emergency monthly refresh completed by {username}: "
            f"cleared {cleared_count} initiatives"
        )

        result["cleared"] = True
        result["clearedCount"] = cleared_count

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TopX] Error in emergency monthly refresh: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to perform emergency monthly refresh: {str(e)}")


# ==================== Audit History Endpoints ====================


@router.get("/initiatives/{initiative_id}/history")
async def get_initiative_history(
    initiative_id: int,
    field_name: Optional[str] = Query(None, description="Filter by specific field (e.g., 'impact_health_flag')"),
    limit: int = Query(20, ge=1, le=100, description="Number of records to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Fetch audit history for an initiative.

    Returns change history for initiative-level fields (e.g., impact_health_flag).

    Permissions: Admin only (top40_scorecard tile admin)
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to view audit history"
            )

        from app.storage.models import TopxInitiativesHistory

        # Translate frontend field name to database field name
        db_field_name = FRONTEND_TO_DB_FIELD_MAP.get(field_name, field_name) if field_name else None

        # Build query
        query = session.query(TopxInitiativesHistory).filter_by(initiative_id=initiative_id)

        if db_field_name:
            query = query.filter_by(field_name=db_field_name)

        # Get total count
        total = query.count()

        # Get records with pagination
        records = (
            query.order_by(TopxInitiativesHistory.changed_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

        # Format response (translate database field names to frontend format)
        data = [
            {
                "historyId": record.history_id,
                "initiativeId": record.initiative_id,
                "fieldName": DB_TO_FRONTEND_FIELD_MAP.get(record.field_name, record.field_name),
                "oldValue": record.old_value,
                "newValue": record.new_value,
                "changedBy": record.changed_by,
                "changedAt": record.changed_at.isoformat() + "Z" if record.changed_at else None,
                "source": record.source,
            }
            for record in records
        ]

        return {
            "data": data,
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Error fetching initiative history for initiative {initiative_id}: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch initiative history: {str(e)}"
        )


@router.get("/initiatives/{initiative_id}/metrics/{metric_id}/history")
async def get_metric_history(
    initiative_id: int,
    metric_id: int,
    field_name: Optional[str] = Query(None, description="Filter by field (e.g., 'baseline', 'target')"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Fetch audit history for a metric's definition fields.

    Returns change history for metric attributes (name, baseline, target, midas_metric_url).

    Permissions: Admin only (top40_scorecard tile admin)
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to view audit history"
            )

        from app.storage.models import TopxSuccessMetricsHistory

        # Translate frontend field name to database field name
        db_field_name = FRONTEND_TO_DB_FIELD_MAP.get(field_name, field_name) if field_name else None

        # Build query
        query = session.query(TopxSuccessMetricsHistory).filter_by(metric_id=metric_id)

        if db_field_name:
            query = query.filter_by(field_name=db_field_name)

        # Get total count
        total = query.count()

        # Get records with pagination
        records = (
            query.order_by(TopxSuccessMetricsHistory.changed_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

        # Format response (translate database field names to frontend format)
        data = [
            {
                "historyId": record.history_id,
                "metricId": record.metric_id,
                "initiativeId": record.initiative_id,
                "fieldName": DB_TO_FRONTEND_FIELD_MAP.get(record.field_name, record.field_name),
                "oldValue": record.old_value,
                "newValue": record.new_value,
                "changedBy": record.changed_by,
                "changedAt": record.changed_at.isoformat() + "Z" if record.changed_at else None,
                "source": record.source,
            }
            for record in records
        ]

        return {
            "data": data,
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Error fetching metric history for metric {metric_id}: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch metric history: {str(e)}"
        )


@router.get("/initiatives/{initiative_id}/metrics/{metric_id}/actuals/history")
async def get_actuals_history(
    initiative_id: int,
    metric_id: int,
    period: Optional[str] = Query(None, description="Filter by period (e.g., '2026-01')"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Fetch audit history for period-specific manual actuals.

    Returns change history for actual_value and actual_formatted fields.

    Permissions: Admin only (top40_scorecard tile admin)
    """
    try:
        username, groups = user_info
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to view audit history"
            )

        from app.storage.models import TopxSuccessMetricsActualsHistory

        # Note: field_name parameter not used in this endpoint signature yet
        # But if added, would need translation via FRONTEND_TO_DB_FIELD_MAP

        # Build query
        query = session.query(TopxSuccessMetricsActualsHistory).filter_by(metric_id=metric_id)

        if period:
            query = query.filter_by(period=period)

        # Get total count
        total = query.count()

        # Get records with pagination
        records = (
            query.order_by(TopxSuccessMetricsActualsHistory.changed_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

        # Format response (translate database field names to frontend format)
        data = [
            {
                "historyId": record.history_id,
                "metricId": record.metric_id,
                "initiativeId": record.initiative_id,
                "period": record.period,
                "fieldName": DB_TO_FRONTEND_FIELD_MAP.get(record.field_name, record.field_name),
                "oldValue": record.old_value,
                "newValue": record.new_value,
                "changedBy": record.changed_by,
                "changedAt": record.changed_at.isoformat() + "Z" if record.changed_at else None,
                "source": record.source,
            }
            for record in records
        ]

        return {
            "data": data,
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Error fetching actuals history for metric {metric_id}: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch actuals history: {str(e)}"
        )


# ==================== Metric Notes Endpoints ====================


@router.get("/initiatives/{initiative_id}/metrics/{metric_id}/notes")
async def get_metric_notes(
    initiative_id: int,
    metric_id: int,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Fetch all notes for a specific metric (name, baseline, target fields).

    Returns a dictionary with notes for each field (or null if no note exists).
    All authenticated TopX users can view notes (read-only for non-admins).

    Permissions: All authenticated users (no admin check required)
    """
    try:
        username, groups = user_info
        logger.info(f"[TopX] Fetching notes for metric {metric_id} by user: {username}")

        from app.storage.models import TopxMetricNotes

        # Fetch all notes for this metric
        notes = (
            session.query(TopxMetricNotes)
            .filter_by(metric_id=metric_id)
            .all()
        )

        # Build response dict with notes keyed by field name (using frontend names)
        response_data = {
            "name": None,
            "baseline": None,
            "target": None,
        }

        for note in notes:
            # Translate database field name to frontend field name
            frontend_field = DB_TO_FRONTEND_FIELD_MAP.get(note.field_name, note.field_name)

            response_data[frontend_field] = {
                "noteId": note.note_id,
                "metricId": note.metric_id,
                "initiativeId": note.initiative_id,
                "fieldName": frontend_field,
                "noteText": note.note_text,
                "createdBy": note.created_by,
                "createdAt": note.created_at.isoformat() + "Z" if note.created_at else None,
                "updatedBy": note.updated_by,
                "updatedAt": note.updated_at.isoformat() + "Z" if note.updated_at else None,
            }

        return {"data": response_data}

    except Exception as e:
        logger.error(
            f"[TopX] Error fetching notes for metric {metric_id}: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch notes: {str(e)}"
        )


class CreateNoteRequest(BaseModel):
    """Request to create or update a note"""
    fieldName: str
    noteText: str


@router.post("/initiatives/{initiative_id}/metrics/{metric_id}/notes")
async def create_or_update_note(
    initiative_id: int,
    metric_id: int,
    payload: CreateNoteRequest,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Create or update a note for a specific metric field.

    If a note already exists for this field, it will be updated (overwrite).
    Only one note per metric per field.

    Permissions: Admin only (TopX admins or OmniAgent super admins)
    """
    try:
        username, groups = user_info

        # Check admin permission
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(
                status_code=403,
                detail="Admin access required to add/edit notes"
            )

        logger.info(
            f"[TopX] Creating/updating note for metric {metric_id}, "
            f"field {payload.fieldName} by admin: {username}"
        )

        # Validate field name (translate frontend to database field name)
        db_field_name = FRONTEND_TO_DB_FIELD_MAP.get(payload.fieldName)
        if db_field_name not in ["metric_name", "baseline", "target"]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid field name. Allowed: name, baseline, target"
            )

        # Validate note text
        note_text = payload.noteText.strip()
        if not note_text:
            raise HTTPException(
                status_code=400,
                detail="Note text cannot be empty"
            )
        if len(note_text) > 2000:
            raise HTTPException(
                status_code=413,
                detail="Note text exceeds 2000 character limit"
            )

        # Verify metric exists and get initiative_id for denormalization
        from app.storage.models import Top40Metric, TopxMetricNotes

        metric = session.query(Top40Metric).filter_by(id=metric_id).first()
        if not metric:
            raise HTTPException(status_code=404, detail="Metric not found")

        # Check if note already exists
        existing_note = (
            session.query(TopxMetricNotes)
            .filter_by(metric_id=metric_id, field_name=db_field_name)
            .first()
        )

        if existing_note:
            # Update existing note
            existing_note.note_text = note_text
            existing_note.updated_by = username
            existing_note.updated_at = datetime.utcnow()
            session.commit()
            note = existing_note
            logger.info(f"[TopX] Note updated: note_id={note.note_id}")
        else:
            # Create new note
            note = TopxMetricNotes(
                metric_id=metric_id,
                initiative_id=metric.initiative_id,  # Denormalized from metric
                field_name=db_field_name,
                note_text=note_text,
                created_by=username,
                created_at=datetime.utcnow(),
            )
            session.add(note)
            session.commit()
            logger.info(f"[TopX] Note created: note_id={note.note_id}")

        # Return created/updated note
        return {
            "noteId": note.note_id,
            "metricId": note.metric_id,
            "initiativeId": note.initiative_id,
            "fieldName": payload.fieldName,  # Return frontend field name
            "noteText": note.note_text,
            "createdBy": note.created_by,
            "createdAt": note.created_at.isoformat() + "Z" if note.created_at else None,
            "updatedBy": note.updated_by,
            "updatedAt": note.updated_at.isoformat() + "Z" if note.updated_at else None,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[TopX] Error creating/updating note for metric {metric_id}: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create/update note: {str(e)}"
        )


@router.delete("/initiatives/{initiative_id}/metrics/{metric_id}/notes/{field_name}")
async def delete_note(
    initiative_id: int,
    metric_id: int,
    field_name: str,
    session: Session = Depends(get_session),
    user_info: tuple = Depends(get_current_user_info),
):
    """
    Delete a note for a specific metric field.

    Permissions: Admin only (TopX admins or OmniAgent super admins)
    """
    try:
        username, groups = user_info

        # Check admin permission
        if not is_tile_admin(username, groups, "top40_scorecard"):
            raise HTTPException(
                status_code=403,
                detail="Admin access required to delete notes"
            )

        logger.info(
            f"[TopX] Deleting note for metric {metric_id}, field {field_name} by admin: {username}"
        )

        # Validate field name (translate frontend to database field name)
        db_field_name = FRONTEND_TO_DB_FIELD_MAP.get(field_name)
        if db_field_name not in ["metric_name", "baseline", "target"]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid field name. Allowed: name, baseline, target"
            )

        from app.storage.models import TopxMetricNotes

        # Find and delete note
        note = (
            session.query(TopxMetricNotes)
            .filter_by(metric_id=metric_id, field_name=db_field_name)
            .first()
        )

        if not note:
            raise HTTPException(status_code=404, detail="Note not found")

        session.delete(note)
        session.commit()

        logger.info(f"[TopX] Note deleted: note_id={note.note_id}")

        # Return 204 No Content
        return JSONResponse(status_code=204, content=None)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"[TopX] Error deleting note for metric {metric_id}: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete note: {str(e)}"
        )


# ==================== Re-knew Chat Bot ====================

# Agent name used for system prompt override storage
_REKNEW_AGENT_NAME = "topx_reknew"

class TopXChatRequest(BaseModel):
    """Request model for TopX Re-knew chat bot."""
    message: str = Field(..., min_length=1, max_length=2000, description="User's question")
    context: str = Field(..., max_length=50000, description="Dashboard context from frontend")
    session_id: str = Field(..., description="Session UUID for conversation history. Generate once per session (UUID v4) and persist in localStorage. Pass a new UUID to start a fresh conversation.")


class RenewFeedbackRequest(BaseModel):
    """Feedback on a Re-knew bot response."""
    message_id: str = Field(..., description="ID of the assistant message being rated")
    rating: str = Field(..., pattern="^(up|down)$", description="'up' for thumbs up, 'down' for thumbs down")
    follow_up: Optional[str] = Field(None, max_length=2000, description="Optional follow-up text explaining what was wrong (thumbs down only)")


# Default system prompt — can be overridden by admins via the Re-knew Configuration panel
TOPX_REKNEW_SYSTEM_PROMPT = """You are Re-knew, an AI assistant for the TopX Impact Score Card dashboard at Enterprise.

**Your role:**
- Answer questions about TopX initiatives, metrics, health status, targets, and trends
- Use the tools available to look up live data and knowledge documents when the dashboard context is insufficient
- Provide concise, data-driven insights using bullet points and markdown formatting

**Initiative Health Statuses:**
- **Achieved**: Initiative met or exceeded target
- **On Track**: Progressing well toward target
- **At Risk**: Behind target, needs attention
- **Impact WIP**: Work in progress, impact not yet measurable
- **Not Launched**: Not yet started

**Tool usage guidelines:**
- Dashboard context (passed in the message) is your first source — use it for simple questions
- Call `get_initiatives_summary` or `get_initiative_detail` for precise metrics, targets, and actuals
- Call `get_metrics_gap_analysis` when asked about gap to targets or which initiatives are furthest behind
- Call `get_aop_at_risk_initiatives` when asked about AOP risk or 2026 impact commitments
- Call `get_unlaunched_initiatives_with_timeline` when asked about unlaunched initiatives
- Call `query_knowledge_documents` for any question about process, guidelines, plans, context,
  or background not available in the dashboard data — this includes but is not limited to:
  why targets were revised, PIC/owner assignments, how-to questions, rollout timelines,
  agenda items, tracker status, and any other curated reference material admins have registered

**Answer quality:**
- For multi-step questions, reason through each part before synthesising your answer
- Cite the source of your answer: "Based on [Dashboard Data / Initiative Detail / Knowledge Documents]"
- For comparisons, reference monthly actuals data and include TF Lead and health status
- If information is genuinely unavailable, say so clearly rather than guessing

**Tone:** Professional, concise, data-driven."""


def _get_effective_reknew_system_prompt(db_session) -> str:
    """Return the admin-overridden system prompt, or the default if none is set."""
    from app.storage.system_prompt_repository import SystemPromptOverrideRepository
    repo = SystemPromptOverrideRepository(db_session)
    override = repo.get_override(_REKNEW_AGENT_NAME)
    return override.content if override else TOPX_REKNEW_SYSTEM_PROMPT


@router.post("/chat", summary="Re-knew AI Chat for TopX Dashboard")
async def topx_reknew_chat(
    request: TopXChatRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> StreamingResponse:
    """
    Re-knew AI chat endpoint for TopX dashboard.

    Runs a LangGraph ReAct agent with TopX data tools and Google Drive knowledge
    document tools. Supports optional stateful multi-turn conversation via session_id.

    Returns:
        StreamingResponse: Server-Sent Events stream with chat response
    """
    username, groups = user_info

    from app.agents.config.permissions import can_access_topx_chat
    if not can_access_topx_chat(username, groups):
        raise HTTPException(
            status_code=403,
            detail="Access denied. Re-knew bot is currently available to TopX admins only."
        )

    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    logger.info(
        "TopX chat query from user='%s' session_id=%s msg_len=%d ctx_len=%d",
        username, request.session_id, len(request.message), len(request.context),
    )

    # Load effective system prompt (admin override or default)
    system_prompt = _get_effective_reknew_system_prompt(db)

    # Ensure session record exists in adk_sessions
    from app.storage.conversation_service import ConversationService
    try:
        ConversationService.ensure_session_exists(
            session_id=request.session_id,
            user_id=username,
            app_name=_REKNEW_AGENT_NAME,
            agent_type=_REKNEW_AGENT_NAME,
            db=db,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    # Build initial user message — include dashboard context so simple questions
    # don't need a tool call
    user_msg = (
        f"Dashboard context (use this first; call tools when more detail is needed):\n"
        f"{request.context}\n\n"
        f"Question: {request.message}"
    )

    async def event_stream():
        """Generate Server-Sent Events stream."""
        import time
        import uuid
        from app.agents.config import LLMProvider
        from app.core.config import app_config
        from app.llm.router import ModelRouter
        from app.streaming.agent_config import get_checkpointer_context
        from app.tools.top40_tools import REKNEW_TOOLS
        from app.utils.conversation_utils import process_private_message
        from langchain_core.messages import HumanMessage
        from langgraph.prebuilt import create_react_agent

        # Only encrypt if both the feature flag is on AND the key is properly configured
        _encrypt = app_config.feature_use_message_encryption and bool(
            getattr(app_config, "chat_encryption_key", None)
            and str(getattr(app_config, "chat_encryption_key", "")).strip() not in ("", "0")
        )
        _model_id = "google/gemini-3.1-pro-preview"

        # Store user message (encrypt if enabled)
        user_content_stored = process_private_message(username, request.message) if _encrypt else request.message
        ConversationService.add_message(
            session_id=request.session_id,
            role="user",
            content=user_content_stored,
            timestamp=time.time(),
            user_id=username,
            encryption_enabled=False,  # already encrypted above if needed
            model_id=_model_id,
        )

        try:
            # Build LLM with tools
            llm = ModelRouter.create_llm(
                provider=LLMProvider.GOOGLE,
                google_model=_model_id,
                temperature=1.0,
                timeout=120,
                max_tokens=8192,
                use_non_tracking_gpt_key=False,
            )
            llm_with_tools = llm.bind_tools(REKNEW_TOOLS)

            agent_config = {
                "configurable": {
                    "thread_id": request.session_id,
                    "system_message": system_prompt,
                }
            }

            assistant_chunks = []
            async with await get_checkpointer_context() as checkpointer:
                agent = create_react_agent(
                    llm_with_tools,
                    REKNEW_TOOLS,
                    checkpointer=checkpointer,
                )

                # Stream LLM output tokens only (skip tool call / tool result events)
                async for event in agent.astream_events(
                    {"messages": [HumanMessage(content=user_msg)]},
                    config=agent_config,
                    version="v2",
                ):
                    if event["event"] == "on_chat_model_stream":
                        chunk = event["data"].get("chunk")
                        if chunk and hasattr(chunk, "content") and chunk.content:
                            # Skip tool-call chunks (content is a list of dicts for those)
                            if isinstance(chunk.content, str):
                                assistant_chunks.append(chunk.content)
                                yield f"data: {json.dumps({'type': 'text', 'content': chunk.content})}\n\n"

            # Store assistant response after streaming completes
            full_response = "".join(assistant_chunks)
            if full_response:
                assistant_content_stored = process_private_message(username, full_response) if _encrypt else full_response
                message_id = str(uuid.uuid4())
                ConversationService.add_message(
                    session_id=request.session_id,
                    role="assistant",
                    content=assistant_content_stored,
                    timestamp=time.time(),
                    user_id=username,
                    encryption_enabled=False,  # already encrypted above if needed
                    model_id=_model_id,
                    metadata_json={"message_id": message_id, "feedback": None},
                )
                yield f"data: {json.dumps({'type': 'done', 'message_id': message_id})}\n\n"
            else:
                yield f"data: {json.dumps({'type': 'done'})}\n\n"

            logger.info("TopX chat completed for user='%s' session_id=%s", username, request.session_id)

        except Exception as e:
            logger.error("TopX chat error for user='%s': %s", username, str(e), exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': 'Failed to process your request. Please try again.'})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat/feedback", summary="Submit feedback on a Re-knew response")
async def topx_reknew_feedback(
    payload: RenewFeedbackRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """
    Submit thumbs-up or thumbs-down feedback for a Re-knew response.

    - Thumbs up: records the rating, returns immediately (no agent call).
    - Thumbs down: records the rating, then asks the agent a follow-up
      question ("How could that answer have been better? User said: <follow_up>")
      and streams the improved response as SSE — same format as /chat.
    """
    from app.storage.connection import SessionLocal
    username, groups = user_info

    from app.agents.config.permissions import can_access_topx_chat
    if not can_access_topx_chat(username, groups):
        raise HTTPException(status_code=403, detail="Access denied.")

    # Persist feedback into metadata_json of the assistant message
    # metadata_json is a JSON column (not JSONB), so we query with cast or Python-side filter
    def _find_message_by_id(message_id: str):
        from app.storage.models import ConversationMessage as ConversationMessageModel
        from sqlalchemy import cast
        from sqlalchemy.dialects.postgresql import JSONB
        return db.query(ConversationMessageModel).filter(
            cast(ConversationMessageModel.metadata_json, JSONB)["message_id"].astext == message_id
        ).first()

    try:
        msg = _find_message_by_id(payload.message_id)
        if msg:
            meta = dict(msg.metadata_json or {})
            meta["feedback"] = payload.rating
            if payload.follow_up:
                meta["feedback_text"] = payload.follow_up
            msg.metadata_json = meta
            db.commit()
    except Exception as exc:
        logger.warning("Failed to persist Re-knew feedback for message_id=%s: %s", payload.message_id, exc)

    # Thumbs up — nothing more to do
    if payload.rating == "up":
        return {"status": "ok"}

    # Thumbs down — stream a follow-up response from the agent
    # We need the session_id to resume the conversation; derive it from the message row
    session_id = None
    try:
        msg = _find_message_by_id(payload.message_id)
        if msg:
            session_id = msg.session_id
    except Exception:
        pass

    if not session_id:
        raise HTTPException(status_code=404, detail="Message not found or session unavailable.")

    system_prompt = _get_effective_reknew_system_prompt(db)
    follow_up_text = payload.follow_up or "Please reconsider your previous answer and provide a more accurate or helpful response."
    follow_up_msg = (
        f"The user rated your previous answer as unhelpful. "
        f"Their feedback: \"{follow_up_text}\". "
        f"Please revise or improve your previous answer based on this feedback."
    )

    async def feedback_stream():
        import time
        import uuid
        from app.agents.config import LLMProvider
        from app.core.config import app_config
        from app.llm.router import ModelRouter
        from app.streaming.agent_config import get_checkpointer_context
        from app.tools.top40_tools import REKNEW_TOOLS
        from app.utils.conversation_utils import process_private_message
        from langchain_core.messages import HumanMessage
        from langgraph.prebuilt import create_react_agent

        _encrypt = app_config.feature_use_message_encryption and bool(
            getattr(app_config, "chat_encryption_key", None)
            and str(getattr(app_config, "chat_encryption_key", "")).strip() not in ("", "0")
        )
        _model_id = "google/gemini-3.1-pro-preview"

        try:
            llm = ModelRouter.create_llm(
                provider=LLMProvider.GOOGLE,
                google_model=_model_id,
                temperature=1.0,
                timeout=120,
                max_tokens=8192,
                use_non_tracking_gpt_key=False,
            )
            agent_config = {
                "configurable": {
                    "thread_id": session_id,
                    "system_message": system_prompt,
                }
            }

            assistant_chunks = []
            async with await get_checkpointer_context() as checkpointer:
                agent = create_react_agent(llm.bind_tools(REKNEW_TOOLS), REKNEW_TOOLS, checkpointer=checkpointer)
                async for event in agent.astream_events(
                    {"messages": [HumanMessage(content=follow_up_msg)]},
                    config=agent_config,
                    version="v2",
                ):
                    if event["event"] == "on_chat_model_stream":
                        chunk = event["data"].get("chunk")
                        if chunk and hasattr(chunk, "content") and chunk.content:
                            if isinstance(chunk.content, str):
                                assistant_chunks.append(chunk.content)
                                yield f"data: {json.dumps({'type': 'text', 'content': chunk.content})}\n\n"

            full_response = "".join(assistant_chunks)
            if full_response:
                stored = process_private_message(username, full_response) if _encrypt else full_response
                new_message_id = str(uuid.uuid4())
                from app.storage.conversation_service import ConversationService
                ConversationService.add_message(
                    session_id=session_id,
                    role="assistant",
                    content=stored,
                    timestamp=time.time(),
                    user_id=username,
                    encryption_enabled=False,
                    model_id=_model_id,
                    metadata_json={"message_id": new_message_id, "feedback": None, "revised_for": payload.message_id},
                )
                yield f"data: {json.dumps({'type': 'done', 'message_id': new_message_id})}\n\n"
            else:
                yield f"data: {json.dumps({'type': 'done'})}\n\n"

        except Exception as e:
            logger.error("Re-knew feedback stream error: %s", e, exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': 'Failed to process feedback. Please try again.'})}\n\n"

    return StreamingResponse(
        feedback_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ==================== Re-knew Admin Configuration ====================

# --- Pydantic models ---

class RenewDocCreate(BaseModel):
    """Register a new Google Drive document for Re-knew context."""
    drive_url: str = Field(..., description="Full Google Drive / Docs / Sheets URL")
    max_chars: int = Field(30000, ge=1000, le=200000, description="Max characters to cache")
    doc_category: str = Field("reference", description="Document category: 'reference' (general) or 'newsletter' (past newsletters)")
    # anchor_user_id is derived from the logged-in admin on the backend — not supplied by the client


class RenewDocPatch(BaseModel):
    """Partial update for a registered document."""
    is_active: Optional[bool] = None
    max_chars: Optional[int] = Field(None, ge=1000, le=200000)
    doc_category: Optional[str] = Field(None, description="Document category: 'reference' or 'newsletter'")


class RenewDocResponse(BaseModel):
    id: int
    drive_url: str
    drive_file_id: str
    drive_file_name: Optional[str]
    mime_type: Optional[str]
    web_view_link: Optional[str]
    is_active: bool
    doc_category: str = "reference"
    max_chars: int
    anchor_user_id: Optional[str]
    last_fetched_at: Optional[datetime]
    last_fetch_status: Optional[str]
    fetch_error: Optional[str]
    token_estimate: Optional[int]
    created_by: Optional[str]
    updated_at: Optional[datetime]


class RenewSystemPromptResponse(BaseModel):
    content: str
    is_override: bool
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None


class RenewSystemPromptUpdate(BaseModel):
    content: str = Field(..., min_length=10, description="New system prompt content")


def _assert_reknew_admin(username: str, groups: list[str]) -> None:
    from app.agents.config.permissions import can_admin_reknew
    if not can_admin_reknew(username, groups):
        raise HTTPException(status_code=403, detail="TopX admin access required.")


def _doc_to_response(doc) -> RenewDocResponse:
    return RenewDocResponse(
        id=doc.id,
        drive_url=doc.drive_url,
        drive_file_id=doc.drive_file_id,
        drive_file_name=doc.drive_file_name,
        mime_type=doc.mime_type,
        web_view_link=doc.web_view_link,
        is_active=doc.is_active,
        doc_category=getattr(doc, "doc_category", None) or "reference",
        max_chars=doc.max_chars,
        anchor_user_id=doc.anchor_user_id,
        last_fetched_at=doc.last_fetched_at,
        last_fetch_status=doc.last_fetch_status,
        fetch_error=doc.fetch_error,
        token_estimate=doc.token_estimate,
        created_by=doc.created_by,
        updated_at=doc.updated_at,
    )


# --- System prompt endpoints ---

@router.get("/admin/reknew-config/system-prompt", summary="Get Re-knew system prompt")
async def get_reknew_system_prompt(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> RenewSystemPromptResponse:
    """Return the current effective system prompt (admin override or default)."""
    username, groups = user_info
    _assert_reknew_admin(username, groups)

    from app.storage.system_prompt_repository import SystemPromptOverrideRepository
    repo = SystemPromptOverrideRepository(db)
    override = repo.get_override(_REKNEW_AGENT_NAME)
    if override:
        return RenewSystemPromptResponse(
            content=override.content,
            is_override=True,
            updated_at=override.updated_at,
            updated_by=override.updated_by,
        )
    return RenewSystemPromptResponse(content=TOPX_REKNEW_SYSTEM_PROMPT, is_override=False)


@router.put("/admin/reknew-config/system-prompt", summary="Update Re-knew system prompt")
async def update_reknew_system_prompt(
    payload: RenewSystemPromptUpdate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> RenewSystemPromptResponse:
    """Save an admin override for the Re-knew system prompt."""
    username, groups = user_info
    _assert_reknew_admin(username, groups)

    from app.storage.system_prompt_repository import SystemPromptOverrideRepository
    repo = SystemPromptOverrideRepository(db)
    override = repo.upsert_override(_REKNEW_AGENT_NAME, payload.content, username)
    return RenewSystemPromptResponse(
        content=override.content,
        is_override=True,
        updated_at=override.updated_at,
        updated_by=override.updated_by,
    )


@router.delete("/admin/reknew-config/system-prompt", status_code=204, summary="Reset Re-knew system prompt")
async def reset_reknew_system_prompt(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Remove admin override — Re-knew reverts to the hardcoded default prompt."""
    username, groups = user_info
    _assert_reknew_admin(username, groups)

    from app.storage.system_prompt_repository import SystemPromptOverrideRepository
    repo = SystemPromptOverrideRepository(db)
    override = repo.get_override(_REKNEW_AGENT_NAME)
    if override:
        db.delete(override)
        db.commit()


# --- Knowledge document endpoints ---

@router.get("/admin/reknew-config/documents", summary="List Re-knew knowledge documents")
async def list_reknew_documents(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> List[RenewDocResponse]:
    """List all registered Google Drive documents with cache status."""
    username, groups = user_info
    _assert_reknew_admin(username, groups)

    from app.storage.top40_repository import TopXKnowledgeDocRepository
    docs = TopXKnowledgeDocRepository(db).get_all()
    return [_doc_to_response(d) for d in docs]


@router.post("/admin/reknew-config/documents", summary="Register a Google Drive document")
async def create_reknew_document(
    payload: RenewDocCreate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> RenewDocResponse:
    """
    Register a new Google Drive document for Re-knew.

    Resolves file metadata (name, MIME type) from the Drive API using the
    anchor user's stored OAuth token, then triggers an immediate background fetch.
    """
    username, groups = user_info
    _assert_reknew_admin(username, groups)

    from app.apps.non_chat.top40.knowledge_fetcher import resolve_drive_file_metadata
    from app.storage.google_tokens_repository import google_tokens_repository
    from app.storage.top40_repository import TopXKnowledgeDocRepository

    # Verify the registering admin has Google Drive OAuth tokens.
    # If not, return a clear error so the frontend can prompt them to connect.
    tokens = google_tokens_repository.get_tokens(username)
    if not tokens or not tokens.access_token:
        raise HTTPException(
            status_code=403,
            detail=(
                "Google Drive not connected. "
                "Please authenticate via Google OAuth before registering documents."
            ),
        )

    # anchor_user_id is always the admin who registers the document
    anchor_user_id = username

    # Resolve metadata from Drive API (name, MIME type, web view link)
    try:
        meta = await resolve_drive_file_metadata(payload.drive_url, anchor_user_id)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    repo = TopXKnowledgeDocRepository(db)
    doc = repo.create(
        drive_url=payload.drive_url,
        drive_file_id=meta["drive_file_id"],
        drive_file_name=meta["drive_file_name"],
        mime_type=meta["mime_type"],
        web_view_link=meta["web_view_link"],
        anchor_user_id=anchor_user_id,
        max_chars=payload.max_chars,
        doc_category=payload.doc_category,
        created_by=username,
    )

    # Trigger immediate background fetch (don't block the response)
    import asyncio
    from app.apps.non_chat.top40.knowledge_fetcher import fetch_doc_by_id
    asyncio.create_task(fetch_doc_by_id(doc.id))

    return _doc_to_response(doc)


@router.patch("/admin/reknew-config/documents/{doc_id}", summary="Update document settings")
async def patch_reknew_document(
    doc_id: int,
    payload: RenewDocPatch,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> RenewDocResponse:
    """Toggle is_active or update refresh_hours / max_chars for a registered document."""
    username, groups = user_info
    _assert_reknew_admin(username, groups)

    from app.storage.top40_repository import TopXKnowledgeDocRepository
    repo = TopXKnowledgeDocRepository(db)
    updates = payload.model_dump(exclude_none=True)
    doc = repo.patch(doc_id, updates)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found.")
    return _doc_to_response(doc)


@router.delete("/admin/reknew-config/documents/{doc_id}", status_code=204, summary="Remove a document")
async def delete_reknew_document(
    doc_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Remove a document from the registry and delete its cached text."""
    username, groups = user_info
    _assert_reknew_admin(username, groups)

    from app.storage.top40_repository import TopXKnowledgeDocRepository
    deleted = TopXKnowledgeDocRepository(db).delete(doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found.")


@router.post("/admin/reknew-config/documents/{doc_id}/refresh", summary="Force re-fetch a document")
async def refresh_reknew_document(
    doc_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
) -> RenewDocResponse:
    """
    Force an immediate re-fetch of a specific document from Google Drive.

    Useful when a document has just been updated and you don't want to wait
    for the next scheduled refresh.
    """
    username, groups = user_info
    _assert_reknew_admin(username, groups)

    from app.apps.non_chat.top40.knowledge_fetcher import fetch_doc_by_id
    from app.storage.top40_repository import TopXKnowledgeDocRepository

    repo = TopXKnowledgeDocRepository(db)
    doc = repo.get_by_id(doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found.")

    await fetch_doc_by_id(doc_id)

    # Re-read updated state
    db.expire(doc)
    doc = repo.get_by_id(doc_id)
    return _doc_to_response(doc)


# ==================== Newsletter Admin Endpoints ====================

class NewsletterGenerateRequest(BaseModel):
    cycle_id: Optional[int] = None   # defaults to active cycle
    period: Optional[str] = None     # "2026-03", defaults to last complete period


class NewsletterPatchRequest(BaseModel):
    html_content: Optional[str] = None
    announcement_text: Optional[str] = None
    status: Optional[str] = None     # "approved" | "published"
    review_calendar: Optional[list] = None  # [{initiative, forum, date, pic}, ...]
    section_order: Optional[list] = None    # ["at_risk", "on_track", "impact_wip", ...]


class NewsletterBroadcastRequest(BaseModel):
    slack_channel: Optional[str] = None   # overrides NotificationConfig.newsletter_slack_channel
    slack_message: Optional[str] = None   # intro text above PDF in Slack


class NewsletterRefineRequest(BaseModel):
    section: str = Field(..., description="on_track | at_risk | impact_wip | achieved | full | announcement | calendar")
    instruction: str = Field(..., max_length=1000)


def _assert_newsletter_admin(username: str, groups: list[str]) -> None:
    if not is_tile_admin(username, groups, "top40_scorecard"):
        raise HTTPException(status_code=403, detail="TopX admin access required.")


@router.post("/admin/newsletter/generate", summary="Generate newsletter draft from live data")
async def generate_newsletter(
    request: NewsletterGenerateRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Generate a new draft newsletter from live TopX data for the given cycle/period."""
    username, groups = user_info
    _assert_newsletter_admin(username, groups)

    from app.apps.non_chat.top40.newsletter_service import (
        build_newsletter_sections,
        render_newsletter_html,
    )

    repo = Top40Repository(db)

    # Resolve cycle
    cycle_id = request.cycle_id
    if cycle_id is None:
        cycle = repo.get_active_reporting_cycle()
        if cycle is None:
            raise HTTPException(status_code=404, detail="No active reporting cycle found.")
        cycle_id = cycle.id

    # Resolve period
    period = request.period
    if period is None:
        config = repo.get_data_cycle_config()
        if config is None:
            raise HTTPException(status_code=400, detail="Data cycle config not set — cannot auto-resolve period.")
        period = compute_last_complete_period(datetime.utcnow(), config.monthly_refresh_day)

    sections_data = build_newsletter_sections(cycle_id, period, db)
    html_content = render_newsletter_html(sections_data)

    # Persist sections_json without the rendered html (keep it light)
    import copy
    sections_json = copy.deepcopy(sections_data)
    sections_json.pop("announcement_text", None)  # stored separately

    newsletter = repo.create_newsletter(
        cycle_id=cycle_id,
        period=period,
        html_content=html_content,
        sections_json=sections_json,
        announcement_text=sections_data.get("announcement_text", ""),
        generated_by=username,
    )

    return {
        "id": newsletter.id,
        "status": newsletter.status,
        "period": newsletter.period,
        "cycle_id": newsletter.reporting_cycle_id,
        "created_at": newsletter.created_at,
    }


@router.get("/admin/newsletter", summary="List newsletters for active cycle")
async def list_newsletters(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
    cycle_id: Optional[int] = None,
):
    username, groups = user_info
    _assert_newsletter_admin(username, groups)

    repo = Top40Repository(db)
    if cycle_id is None:
        cycle = repo.get_active_reporting_cycle()
        if cycle is None:
            return []
        cycle_id = cycle.id

    newsletters = repo.get_newsletters(cycle_id)
    return [
        {
            "id": n.id,
            "period": n.period,
            "status": n.status,
            "generated_by": n.generated_by,
            "approved_by": n.approved_by,
            "published_by": n.published_by,
            "slack_ts": n.slack_ts,
            "created_at": n.created_at,
            "updated_at": n.updated_at,
        }
        for n in newsletters
    ]


@router.get("/admin/newsletter/{newsletter_id}/preview", summary="Preview newsletter HTML")
async def preview_newsletter(
    newsletter_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, groups = user_info
    _assert_newsletter_admin(username, groups)

    repo = Top40Repository(db)
    newsletter = repo.get_newsletter(newsletter_id)
    if newsletter is None:
        raise HTTPException(status_code=404, detail="Newsletter not found.")

    # Always re-render from sections_json so section ordering and template changes
    # are reflected immediately without requiring a new generate cycle.
    if newsletter.sections_json:
        from app.apps.non_chat.top40.newsletter_service import render_newsletter_html
        html = render_newsletter_html(newsletter.sections_json)
        repo.update_newsletter(newsletter_id, html_content=html)
        db.commit()
    else:
        html = newsletter.html_content or ""

    return Response(
        content=html,
        media_type="text/html",
        headers={"Cache-Control": "no-store"},
    )


@router.patch("/admin/newsletter/{newsletter_id}", summary="Edit or approve a newsletter draft")
async def patch_newsletter(
    newsletter_id: int,
    request: NewsletterPatchRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, groups = user_info
    _assert_newsletter_admin(username, groups)

    repo = Top40Repository(db)
    newsletter = repo.get_newsletter(newsletter_id)
    if newsletter is None:
        raise HTTPException(status_code=404, detail="Newsletter not found.")

    from app.apps.non_chat.top40.newsletter_service import render_newsletter_html

    updates: dict = {}
    if request.html_content is not None:
        updates["html_content"] = request.html_content
    if request.announcement_text is not None:
        updates["announcement_text"] = request.announcement_text
    if request.status is not None:
        if request.status not in ("draft", "approved", "published"):
            raise HTTPException(status_code=400, detail="status must be draft | approved | published")
        updates["status"] = request.status
        if request.status == "approved":
            updates["approved_by"] = username
        elif request.status == "published":
            updates["published_by"] = username

    # When calendar, announcement, or section_order changes, re-render html_content from sections_json
    needs_rerender = (
        request.review_calendar is not None
        or request.section_order is not None
        or (request.announcement_text is not None and request.html_content is None)
    )
    if needs_rerender:
        import copy
        sections_json = copy.deepcopy(newsletter.sections_json or {})
        if request.review_calendar is not None:
            sections_json["review_calendar"] = request.review_calendar
        if request.section_order is not None:
            sections_json["section_order"] = request.section_order
        if request.announcement_text is not None:
            sections_json["announcement_text"] = request.announcement_text
        else:
            sections_json["announcement_text"] = newsletter.announcement_text or ""
        updates["sections_json"] = sections_json
        updates["html_content"] = render_newsletter_html(sections_json)

    newsletter = repo.update_newsletter(newsletter_id, **updates)
    return {
        "id": newsletter.id,
        "status": newsletter.status,
        "updated_at": newsletter.updated_at,
    }


@router.get("/admin/newsletter/{newsletter_id}/pdf", summary="Export newsletter as PDF")
async def export_newsletter_pdf(
    newsletter_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, groups = user_info
    _assert_newsletter_admin(username, groups)

    repo = Top40Repository(db)
    newsletter = repo.get_newsletter(newsletter_id)
    if newsletter is None:
        raise HTTPException(status_code=404, detail="Newsletter not found.")
    if not newsletter.html_content:
        raise HTTPException(status_code=400, detail="Newsletter has no HTML content to export.")

    from app.apps.non_chat.top40.newsletter_service import render_newsletter_pdf

    pdf_bytes = render_newsletter_pdf(newsletter.html_content)
    filename = f"topx-newsletter-{newsletter.period}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/admin/newsletter/{newsletter_id}/broadcast", summary="Broadcast newsletter PDF to Slack")
async def broadcast_newsletter(
    newsletter_id: int,
    request: NewsletterBroadcastRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, groups = user_info
    _assert_newsletter_admin(username, groups)

    repo = Top40Repository(db)
    newsletter = repo.get_newsletter(newsletter_id)
    if newsletter is None:
        raise HTTPException(status_code=404, detail="Newsletter not found.")
    if not newsletter.html_content:
        raise HTTPException(status_code=400, detail="Newsletter has no HTML content to export.")

    # Resolve target channel: request override > NotificationConfig.newsletter_slack_channel
    channel = request.slack_channel
    if not channel:
        config = repo.get_notification_config()
        channel = getattr(config, "newsletter_slack_channel", None) if config else None
    if not channel:
        raise HTTPException(status_code=400, detail="No Slack channel configured. Pass slack_channel or set newsletter_slack_channel in Notifications Config.")

    from app.apps.non_chat.top40.newsletter_service import render_newsletter_pdf

    pdf_bytes = render_newsletter_pdf(newsletter.html_content)
    filename = f"topx-newsletter-{newsletter.period}.pdf"
    title = f"TopX Impact Newsletter — {newsletter.period}"
    initial_comment = request.slack_message or f"📰 TopX Impact Newsletter for {newsletter.period} is now available!"

    slack_service = TopXSlackService()
    result = await slack_service.send_file_upload(
        channel=channel,
        file_content=pdf_bytes,
        filename=filename,
        title=title,
        initial_comment=initial_comment,
    )

    if not result.get("ok"):
        raise HTTPException(status_code=502, detail=f"Slack upload failed: {result.get('error', 'unknown')}")

    slack_ts = result.get("ts") or result.get("file", {}).get("id")
    slack_file_id = result.get("file", {}).get("id")

    repo.update_newsletter(
        newsletter_id,
        status="published",
        published_by=username,
        slack_channel=channel,
        slack_ts=slack_ts,
        slack_file_id=slack_file_id,
    )

    return {
        "ok": True,
        "slack_ts": slack_ts,
        "slack_file_id": slack_file_id,
        "channel": channel,
    }


@router.post("/admin/newsletter/{newsletter_id}/refine", summary="Refine a newsletter section with Re-knew (SSE)")
async def refine_newsletter_section(
    newsletter_id: int,
    request: NewsletterRefineRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """
    Stream Re-knew's refinement of a specific newsletter section.

    For ALL section types, the backend auto-applies the result to sections_json,
    re-renders html_content, and saves — then emits a final SSE event:
      {"type": "applied", "html_content": "<full re-rendered HTML>"}

    The frontend should load that html_content into the preview iframe on "applied",
    replacing whatever was there before. The caller never needs to PATCH html_content
    with raw LLM output.

    Section types:
    - "calendar"     → LLM returns JSON array of {initiative, forum, date, pic}
    - "announcement" → LLM returns plain text for the announcement block
    - "on_track" | "at_risk" | "impact_wip" | "achieved" | "full"
                     → LLM returns JSON array of updated initiatives:
                       [{name, impact_summary, next_steps}, ...]
    """
    username, groups = user_info
    _assert_newsletter_admin(username, groups)

    repo = Top40Repository(db)
    newsletter = repo.get_newsletter(newsletter_id)
    if newsletter is None:
        raise HTTPException(status_code=404, detail="Newsletter not found.")

    sections_json_snapshot = newsletter.sections_json or {}
    sections = sections_json_snapshot.get("sections", {})

    # Normalise section value: frontend may send display labels like "Full Newsletter"
    _section_aliases = {
        "full newsletter": "full",
        "on track": "on_track",
        "on-track": "on_track",
        "at risk": "at_risk",
        "at-risk": "at_risk",
        "impact wip": "impact_wip",
        "impact-wip": "impact_wip",
        "wip": "impact_wip",
        "achieved": "achieved",
        "sunset": "sunset",
        "announcement": "announcement",
        "calendar": "calendar",
        "review calendar": "calendar",
    }
    # Strip trailing " section" suffix (e.g. "At Risk Section" → "at risk")
    _raw_section = request.section.lower().strip()
    if _raw_section.endswith(" section"):
        _raw_section = _raw_section[: -len(" section")].strip()
    section_key = _section_aliases.get(_raw_section, _raw_section)

    is_calendar = section_key == "calendar"
    is_announcement = section_key == "announcement"

    # Build context sent to LLM
    if is_calendar:
        all_initiatives = [
            {"name": i.get("name"), "health_status": i.get("health_status"), "pa": i.get("pa")}
            for bucket in sections.values() if isinstance(bucket, list)
            for i in bucket
        ]
        section_context = {
            "existing_calendar": sections_json_snapshot.get("review_calendar", []),
            "initiatives": all_initiatives,
        }
        system_prompt = (
            "You are Re-knew, an AI assistant for the TopX monthly newsletter at Enterprise. "
            "Your job is to help build the Impact Review Calendar section. "
            "Return ONLY a valid JSON array of calendar entries, no other text, no markdown fences. "
            "Each entry must have exactly these fields: "
            '{"initiative": string, "forum": string, "date": string, "pic": string}. '
            "forum is one of: WEF, Sponsor Sync, WPC, or similar. "
            "date should be a human-readable string like 'Apr 28, 2026'. "
            "pic is the person in charge (name). "
            "If you don't know a value, use an empty string."
        )
        user_msg = (
            f"Period: {newsletter.period}\n\n"
            f"Existing calendar entries:\n{json.dumps(section_context['existing_calendar'], indent=2)}\n\n"
            f"Available initiatives:\n{json.dumps(section_context['initiatives'], indent=2)}\n\n"
            f"Admin instruction: {request.instruction}\n\n"
            "Return the complete updated calendar as a JSON array only."
        )
    elif is_announcement:
        system_prompt = (
            "You are Re-knew, an AI writing assistant for the TopX monthly newsletter at Enterprise. "
            "You help draft and refine the opening announcement block. "
            "Return only the refined announcement text — no preamble, no explanation, no markdown."
        )
        user_msg = (
            f"Current announcement:\n{newsletter.announcement_text or '(empty)'}\n\n"
            f"Instruction: {request.instruction}\n\n"
            "Return only the updated announcement text."
        )
    elif section_key == "full":
        # Full newsletter — structural instructions (reorder, restructure).
        # Send just a summary of what's in each section; LLM returns
        # {"sections": {"on_track": [names...], "at_risk": [names...], ...}}
        section_summary = {
            bucket_key: [i.get("name", "") for i in bucket]
            for bucket_key, bucket in sections.items() if isinstance(bucket, list)
        }
        system_prompt = (
            "You are Re-knew, an AI assistant for the TopX monthly newsletter at Enterprise. "
            "You help reorder the newsletter sections based on admin instructions. "
            "Valid section keys: on_track, at_risk, impact_wip, achieved, sunset. "
            "Return ONLY a valid JSON object — no markdown fences, no explanation. "
            'Format: {"section_order": ["at_risk", "on_track", "impact_wip", "achieved", "sunset"]}. '
            "Include ALL section keys that have initiatives. Do not add or remove any keys."
        )
        user_msg = (
            f"Current section order: {list(section_summary.keys())}\n"
            f"Sections with initiatives: {[k for k, v in section_summary.items() if v]}\n\n"
            f"Admin instruction: {request.instruction}\n\n"
            'Return the new order as {"section_order": [...]}.'
        )
    else:
        # Specific initiative section — LLM returns JSON array of updated initiative objects
        section_initiatives = sections.get(section_key, [])
        if not section_initiatives:
            # Unknown section key — return a clear error immediately
            raise HTTPException(
                status_code=400,
                detail=f"Unknown section '{request.section}'. Valid values: on_track, at_risk, impact_wip, achieved, full, announcement, calendar.",
            )
        system_prompt = (
            "You are Re-knew, an AI writing assistant for the TopX monthly newsletter at Enterprise. "
            "You refine initiative impact summaries to be clearer, more concise, and more impactful. "
            "Preserve all factual data (metric values, names, health statuses, percentages). "
            "Return ONLY a valid JSON array — no markdown fences, no explanation, no extra text. "
            "Each element must have exactly these fields: "
            '{"name": string, "impact_summary": string, "next_steps": string or null}.'
        )
        # Trim long summaries to keep prompt concise and avoid empty LLM responses
        flat_initiatives = [
            {
                "name": i.get("name", ""),
                "impact_summary": (i.get("impact_summary") or "")[:400],
                "next_steps": (i.get("next_steps") or None),
            }
            for i in section_initiatives
        ]
        user_msg = (
            f"Section: {section_key}\n\n"
            f"Initiatives ({len(flat_initiatives)} total):\n"
            f"{json.dumps(flat_initiatives, indent=2, default=str)}\n\n"
            f"Admin instruction: {request.instruction}\n\n"
            "Apply the instruction to the relevant initiatives and return the complete updated list "
            "as a JSON array. Preserve all initiative names exactly as given."
        )

    # --- Fetch past newsletter docs (category='newsletter') for additional context ---
    from app.storage.top40_repository import TopXKnowledgeDocRepository
    newsletter_docs = TopXKnowledgeDocRepository(db).get_active_by_category("newsletter")
    if newsletter_docs:
        past_newsletter_context = "\n\n---\n\n".join(
            f"### Previous Newsletter: {doc.drive_file_name or 'Untitled'}\n{doc.extracted_text}"
            for doc in newsletter_docs
            if doc.extracted_text
        )
        if past_newsletter_context and not is_calendar:
            # Inject past newsletter context into the system prompt for all non-calendar sections
            system_prompt += (
                "\n\nYou have access to previous TopX newsletters below. "
                "Use them to understand the writing style, narrative patterns, and how insights "
                "were framed in past months. Draw comparisons to previous months where relevant "
                "(e.g., status transitions, trend continuations, emerging risks). "
                "Do NOT copy text verbatim — use them as reference for tone and depth.\n\n"
                f"--- PREVIOUS NEWSLETTERS ---\n{past_newsletter_context}\n--- END PREVIOUS NEWSLETTERS ---"
            )

    async def event_stream():
        import copy
        import re as _re
        from app.agents.config import LLMProvider
        from app.apps.non_chat.top40.newsletter_service import render_newsletter_html
        from app.llm.router import ModelRouter
        from langchain_core.messages import HumanMessage, SystemMessage

        try:
            llm = ModelRouter.create_llm(
                provider=LLMProvider.ANTHROPIC,
                anthropic_model="global.anthropic.claude-sonnet-4-6",
                temperature=1.0,
                timeout=120,
                max_tokens=4096,
                use_non_tracking_gpt_key=False,
            )

            messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_msg)]

            full_response = ""
            async for chunk in llm.astream(messages):
                text = chunk.content if hasattr(chunk, "content") else str(chunk)
                if text:
                    full_response += text
                    yield f"data: {json.dumps({'type': 'progress', 'content': text})}\n\n"

            if not full_response:
                result = await llm.ainvoke(messages)
                full_response = result.content if hasattr(result, "content") else str(result)

            # --- Apply the result to sections_json and re-render ---
            def _extract_json(text: str) -> str:
                """Extract the first JSON array or object from raw LLM output.
                Handles preamble/postamble text and markdown code fences."""
                # Strip markdown fences
                text = _re.sub(r"```[a-z]*\n?", "", text, flags=_re.IGNORECASE).replace("```", "").strip()
                # Find outermost [ ... ] (array) or { ... } (object)
                for start_char, end_char in (("[", "]"), ("{", "}")):
                    start = text.find(start_char)
                    end = text.rfind(end_char)
                    if start != -1 and end > start:
                        candidate = text[start:end + 1]
                        try:
                            json.loads(candidate)
                            return candidate
                        except json.JSONDecodeError:
                            pass
                return text  # Return original if no valid JSON found

            raw = _extract_json(full_response)
            logger.info("Newsletter refine raw response (first 500 chars): %s", full_response[:500])

            updated_sections_json = copy.deepcopy(sections_json_snapshot)

            if is_announcement:
                # Announcement is plain text — use full_response directly
                announcement_text = full_response.strip()
                updated_sections_json["announcement_text"] = announcement_text
                new_html = render_newsletter_html(updated_sections_json)
                repo.update_newsletter(
                    newsletter_id,
                    announcement_text=announcement_text,
                    sections_json=updated_sections_json,
                    html_content=new_html,
                )
                db.commit()
                yield f"data: {json.dumps({'type': 'applied', 'html_content': new_html})}\n\n"

            elif is_calendar:
                try:
                    calendar_rows = json.loads(raw)
                    if not isinstance(calendar_rows, list):
                        raise json.JSONDecodeError("Expected array", raw, 0)
                    updated_sections_json["review_calendar"] = calendar_rows
                    new_html = render_newsletter_html(updated_sections_json)
                    repo.update_newsletter(
                        newsletter_id,
                        sections_json=updated_sections_json,
                        html_content=new_html,
                    )
                    db.commit()
                    yield f"data: {json.dumps({'type': 'applied', 'html_content': new_html})}\n\n"
                except (json.JSONDecodeError, ValueError) as e:
                    logger.error("Calendar JSON parse failed. Raw: %s", full_response[:1000])
                    yield f"data: {json.dumps({'type': 'error', 'content': 'Re-knew returned invalid JSON for calendar. Please try again.'})}\n\n"

            elif section_key == "full":
                # Full newsletter — structural instructions (reorder sections).
                # LLM returns {"section_order": ["at_risk", "on_track", ...]}
                try:
                    parsed = json.loads(raw)
                    new_order = None
                    if isinstance(parsed, dict) and "section_order" in parsed:
                        new_order = parsed["section_order"]
                    elif isinstance(parsed, dict) and "sections" in parsed:
                        # LLM returned {"sections": {"at_risk": [...], ...}} — derive order from key order
                        new_order = list(parsed["sections"].keys())
                    elif isinstance(parsed, list):
                        new_order = parsed
                    if not new_order:
                        raise ValueError("Could not determine section order from LLM response")
                    updated_sections_json["section_order"] = new_order
                except (json.JSONDecodeError, TypeError, ValueError):
                    logger.warning("Full newsletter refine non-JSON: %s", full_response[:500])
                    _err_msg = 'Structural instructions like re-ordering work best when you target a specific section. Please select a specific section and try again.'
                    yield f"data: {json.dumps({'type': 'error', 'content': _err_msg})}\n\n"
                    yield f"data: {json.dumps({'type': 'done'})}\n\n"
                    return

                new_html = render_newsletter_html(updated_sections_json)
                repo.update_newsletter(
                    newsletter_id,
                    sections_json=updated_sections_json,
                    html_content=new_html,
                )
                db.commit()
                yield f"data: {json.dumps({'type': 'applied', 'html_content': new_html})}\n\n"

            else:
                # Specific initiative section — merge updated impact_summary/next_steps back by name
                parsed_initiatives = None
                parse_raw = raw

                # Retry once if first parse fails: ask LLM to fix its own output
                for attempt in range(2):
                    try:
                        parsed_initiatives = json.loads(parse_raw)
                        if not isinstance(parsed_initiatives, list):
                            raise json.JSONDecodeError("Expected array", parse_raw, 0)
                        break  # success
                    except (json.JSONDecodeError, TypeError):
                        if attempt == 0:
                            logger.warning("Initiative JSON parse failed (attempt 1). Raw: %s", full_response[:500])
                            # Ask LLM to return only the JSON array from its previous response
                            fix_msg = (
                                f"Your previous response could not be parsed as JSON. "
                                f"Return ONLY the raw JSON array, no other text:\n{full_response[:2000]}"
                            )
                            try:
                                fix_result = await llm.ainvoke([
                                    SystemMessage(content="Return only valid JSON. No markdown, no explanation."),
                                    HumanMessage(content=fix_msg),
                                ])
                                parse_raw = _extract_json(fix_result.content if hasattr(fix_result, "content") else str(fix_result))
                            except Exception:
                                pass
                        else:
                            logger.error("Initiative JSON parse failed after retry. Raw: %s", full_response[:1000])
                            yield f"data: {json.dumps({'type': 'error', 'content': 'Re-knew returned invalid JSON. Please try again.'})}\n\n"
                            parsed_initiatives = None

                if parsed_initiatives is not None:
                    updated_by_name = {i["name"]: i for i in parsed_initiatives if "name" in i}
                    bucket = updated_sections_json.get("sections", {}).get(section_key, [])
                    for init in bucket:
                        patch = updated_by_name.get(init.get("name"))
                        if patch:
                            init["impact_summary"] = patch.get("impact_summary", init.get("impact_summary", ""))
                            init["next_steps"] = patch.get("next_steps", init.get("next_steps"))

                    new_html = render_newsletter_html(updated_sections_json)
                    repo.update_newsletter(
                        newsletter_id,
                        sections_json=updated_sections_json,
                        html_content=new_html,
                    )
                    db.commit()
                    yield f"data: {json.dumps({'type': 'applied', 'html_content': new_html})}\n\n"

            yield f"data: {json.dumps({'type': 'done'})}\n\n"

        except Exception as e:
            logger.error("Newsletter refine error: %s", e, exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
