"""Repository for Energon shared reports."""

import logging
import secrets
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.storage.models import EnergonReport
from app.storage.share_viewer_mixin import ShareViewerMixin

logger = logging.getLogger(__name__)


def generate_energon_report_id() -> str:
    """Generate a human-readable report ID encoding the UTC timestamp.

    Format: {YYYYMMDD}-{HHMMSS}-{8-char random hex}
    Example: 20260401-153022-a3f9b2c1
    """
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = secrets.token_hex(5)[:9]
    return f"{ts}-{suffix}"


class EnergonReportRepository(ShareViewerMixin):
    """Repository for managing Energon reports and their shareable links."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _get_share_type(self) -> str:
        return "energon"

    def create_report(
        self,
        energon_report_id: str,
        user_id: str,
        country: str,
        vertical: str,
        product_offering: str,
        analysis_start_date: str,
        analysis_end_date: str,
    ) -> EnergonReport:
        """Insert a report row at generation start. Status is NULL (in progress)."""
        now = datetime.utcnow()
        report = EnergonReport(
            energon_report_id=energon_report_id,
            user_id=user_id,
            country=country,
            vertical=vertical,
            product_offering=product_offering,
            analysis_start_date=analysis_start_date,
            analysis_end_date=analysis_end_date,
            report_html="",
            report_data={},
            report_generation_start_timestamp_utc=now,
            report_generation_end_timestamp_utc=now,
            report_generation_status=None,
            access_count=0,
            last_accessed_at=now,
            created_at=now,
            updated_at=now,
        )
        try:
            self.session.add(report)
            self.session.commit()
            self.session.refresh(report)
            return report
        except IntegrityError as e:
            self.session.rollback()
            raise ValueError(f"Failed to create Energon report: {e!s}") from e

    def mark_complete(
        self,
        energon_report_id: str,
        status: str,
        report_html: str = "",
        report_data: dict[str, Any] | None = None,
        llm_usage: dict[str, Any] | None = None,
        analysis_start_date: str | None = None,
        analysis_end_date: str | None = None,
        failure_detail: dict[str, Any] | None = None,
        stage_completion_log: dict[str, Any] | None = None,
    ) -> bool:
        """Update a report row on pipeline completion or failure.

        On success: writes report_html, report_data, llm_usage, end timestamp, status,
        and optionally corrects analysis_start_date / analysis_end_date.
        On failure: writes end timestamp, status, and optional failure_detail JSONB.
        stage_completion_log can be updated at any status change.
        """
        try:
            report = self.get_by_id(energon_report_id)
            if not report:
                logger.warning("⚡ [Marketing AI - Energon] EnergonReport not found for mark_complete: %s", energon_report_id)
                return False
            report.report_generation_end_timestamp_utc = datetime.utcnow()
            report.report_generation_status = status
            report.updated_at = datetime.utcnow()
            if status == "success":
                report.report_html = report_html
                report.report_data = report_data or {}
                report.llm_usage = llm_usage
                if analysis_start_date:
                    report.analysis_start_date = analysis_start_date
                if analysis_end_date:
                    report.analysis_end_date = analysis_end_date
            elif failure_detail is not None:
                report.failure_detail = failure_detail
            if stage_completion_log is not None:
                report.stage_completion_log = stage_completion_log
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            logger.exception("⚡ [Marketing AI - Energon] Failed to mark Energon report complete: %s", e)
            return False

    def cancel_report(self, energon_report_id: str) -> bool:
        """Mark a report as cancelled. Safe to call even if the report does not exist."""
        try:
            report = self.get_by_id(energon_report_id)
            if not report:
                return False
            if report.report_generation_status in ("success", "failure", "cancelled"):
                return False
            report.report_generation_status = "cancelled"
            report.report_generation_end_timestamp_utc = datetime.utcnow()
            report.updated_at = datetime.utcnow()
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            logger.exception("⚡ [Marketing AI - Energon] Failed to cancel Energon report: %s", e)
            return False

    def is_cancelled(self, energon_report_id: str) -> bool:
        """Return True if the report has been marked cancelled."""
        report = self.get_by_id(energon_report_id)
        return report is not None and report.report_generation_status == "cancelled"

    def record_stage_completion(
        self,
        energon_report_id: str,
        stage_id: str,
        completed_at_utc: datetime | None = None,
    ) -> bool:
        """Record the completion time of a pipeline stage.
        
        Appends to or creates stage_completion_log with: {stage_id: {completed_at_utc, duration_seconds, ...}}.
        """
        try:
            report = self.get_by_id(energon_report_id)
            if not report:
                return False

            if completed_at_utc is None:
                completed_at_utc = datetime.utcnow()

            # Calculate duration from report start
            duration_seconds = (completed_at_utc - report.report_generation_start_timestamp_utc).total_seconds()

            # Initialize or append to log
            log = report.stage_completion_log or {}
            log[stage_id] = {
                "completed_at_utc": completed_at_utc.isoformat(),
                "duration_seconds": int(duration_seconds),
            }
            report.stage_completion_log = log
            report.updated_at = datetime.utcnow()
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            logger.exception("⚡ [Marketing AI - Energon] Failed to record stage completion: %s", e)
            return False

    def get_by_id(self, energon_report_id: str) -> EnergonReport | None:
        """Retrieve a report by its energon_report_id."""
        return (
            self.session.query(EnergonReport)
            .filter(EnergonReport.energon_report_id == energon_report_id)
            .first()
        )

    def increment_access_count(self, energon_report_id: str) -> bool:
        """Increment access_count and update last_accessed_at."""
        try:
            report = self.get_by_id(energon_report_id)
            if report:
                report.increment_access_count()
                report.updated_at = datetime.utcnow()
                self.session.commit()
                return True
            return False
        except Exception:
            self.session.rollback()
            return False
