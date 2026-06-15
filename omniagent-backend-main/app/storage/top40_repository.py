"""
Repository for Top40 Impact Scorecard data management.

Handles CRUD operations for initiatives, metrics, reporting cycles,
period-based success metrics, and point-in-time snapshots.
"""

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.storage.models import (
    DataCycleConfig,
    NotificationConfig,
    Top40Initiative,
    Top40Metric,
    Top40MetricsSnapshot,
    Top40Newsletter,
    Top40ReportingCycle,
    Top40SuccessMetric,
    TopXKnowledgeDoc,
    TopXPageVisit,
)

logger = logging.getLogger(__name__)


class Top40Repository:
    """Repository class for managing Top40 initiatives and metrics in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    # ==================== Reporting Cycle Operations ====================

    def get_active_reporting_cycle(self) -> Optional[Top40ReportingCycle]:
        """Return the single active reporting cycle, or None."""
        try:
            return (
                self.session.query(Top40ReportingCycle)
                .filter(Top40ReportingCycle.is_active.is_(True))
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_reporting_cycle(self, cycle_id: int) -> Optional[Top40ReportingCycle]:
        """Return a reporting cycle by primary key."""
        try:
            return (
                self.session.query(Top40ReportingCycle)
                .filter(Top40ReportingCycle.id == cycle_id)
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_all_reporting_cycles(self) -> List[Top40ReportingCycle]:
        """Return all reporting cycles ordered by year + half descending."""
        try:
            return (
                self.session.query(Top40ReportingCycle)
                .order_by(
                    desc(Top40ReportingCycle.year),
                    desc(Top40ReportingCycle.half),
                )
                .all()
            )
        except Exception:
            self.session.rollback()
            raise

    def create_reporting_cycle(
        self,
        name: str,
        half: str,
        year: int,
        start_month: str,
        end_month: str,
        baseline_month: str,
        baseline_label: str,
        target_label: str,
        current_period: str,
        created_by: Optional[str] = None,
    ) -> Top40ReportingCycle:
        """Create a new reporting cycle (inactive by default)."""
        cycle = Top40ReportingCycle(
            name=name,
            half=half,
            year=year,
            start_month=start_month,
            end_month=end_month,
            baseline_month=baseline_month,
            baseline_label=baseline_label,
            target_label=target_label,
            current_period=current_period,
            is_active=False,
            created_by=created_by,
        )
        try:
            self.session.add(cycle)
            self.session.commit()
            return cycle  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def update_reporting_cycle(
        self,
        cycle_id: int,
        updates: Dict[str, Any],
    ) -> Optional[Top40ReportingCycle]:
        """
        Update a reporting cycle's fields.

        When ``is_active=True`` is being set, deactivates all other cycles first
        to enforce the single-active-cycle constraint.
        """
        try:
            cycle = (
                self.session.query(Top40ReportingCycle)
                .filter(Top40ReportingCycle.id == cycle_id)
                .first()
            )
            if not cycle:
                return None

            # Deactivate all other cycles when activating this one
            if updates.get("is_active") is True:
                self.session.query(Top40ReportingCycle).filter(
                    Top40ReportingCycle.id != cycle_id
                ).update({"is_active": False}, synchronize_session=False)

            allowed_fields = {
                "baseline_label",
                "target_label",
                "current_period",
                "is_active",
            }
            for key, value in updates.items():
                if key in allowed_fields and hasattr(cycle, key):
                    setattr(cycle, key, value)

            cycle.updated_at = datetime.utcnow()
            self.session.commit()
            return cycle  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def advance_current_period(self, cycle_id: int, new_period: str) -> Optional[Top40ReportingCycle]:
        """Advance the current_period of a cycle (called by cron on the 28th)."""
        return self.update_reporting_cycle(cycle_id, {"current_period": new_period})

    # ==================== Initiative Operations ====================

    def get_all_initiatives(self, cycle_id: Optional[int] = None) -> List[Top40Initiative]:
        """Get all Top40 initiatives, optionally filtered by reporting cycle."""
        try:
            query = self.session.query(Top40Initiative)
            if cycle_id is not None:
                query = query.filter(Top40Initiative.reporting_cycle_id == cycle_id)
            return query.order_by(Top40Initiative.id).all()
        except Exception:
            self.session.rollback()
            raise

    def get_initiative(self, initiative_id: int) -> Optional[Top40Initiative]:
        """Get a single initiative by ID."""
        try:
            return (
                self.session.query(Top40Initiative)
                .filter(Top40Initiative.id == initiative_id)
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def create_initiative(
        self,
        initiative: str,
        tf_lead: Optional[str] = None,
        spillover: Optional[str] = None,
        initiative_phase: Optional[str] = None,
        pm: Optional[str] = None,
        pa: Optional[str] = None,
        impact_health_flag: Optional[str] = None,
        impact_summary: Optional[str] = None,
        reporting_cycle_id: Optional[int] = None,
        created_by: Optional[str] = None,
    ) -> Top40Initiative:
        """Create a new Top40 initiative."""
        new_initiative = Top40Initiative(
            initiative=initiative,
            tf_lead=tf_lead,
            spillover=spillover,
            initiative_phase=initiative_phase,
            pm=pm,
            pa=pa,
            impact_health_flag=impact_health_flag,
            impact_summary=impact_summary,
            reporting_cycle_id=reporting_cycle_id,
            created_by=created_by,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        try:
            self.session.add(new_initiative)
            self.session.commit()
            return new_initiative  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def update_initiative(
        self,
        initiative_id: int,
        updates: Dict[str, Any],
    ) -> Optional[Top40Initiative]:
        """
        Update an initiative.

        Supports explicit ``None`` values for nullable fields (e.g. impact_health_flag)
        so callers can clear them during a monthly reset.
        """
        try:
            initiative = (
                self.session.query(Top40Initiative)
                .filter(Top40Initiative.id == initiative_id)
                .first()
            )
            if not initiative:
                return None

            for key, value in updates.items():
                if hasattr(initiative, key):
                    setattr(initiative, key, value)

            initiative.updated_at = datetime.utcnow()
            self.session.commit()
            return initiative  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def delete_initiative(self, initiative_id: int) -> bool:
        """Delete an initiative and its metrics (cascade)."""
        try:
            initiative = (
                self.session.query(Top40Initiative)
                .filter(Top40Initiative.id == initiative_id)
                .first()
            )
            if initiative:
                self.session.delete(initiative)
                self.session.commit()
                return True
            return False
        except Exception:
            self.session.rollback()
            raise

    def reset_initiative_health_flags(self, cycle_id: int) -> int:
        """
        Set impact_health_flag and impact_summary to NULL for launched initiatives in a cycle.

        EXCLUDES initiatives with "Not Launched" status - those preserve their previous month's
        health flag and summary until the initiative actually launches.

        Actuals are NOT cleared - they are stored by period (e.g., "2026-02", "2026-03"), so
        moving to a new period naturally has no actuals until entered manually or fetched via
        Midas scheduled refresh.

        Called by monthly refresh on the configured monthly_refresh_day.
        Returns the number of initiatives updated.
        """
        try:
            from sqlalchemy import or_

            count = (
                self.session.query(Top40Initiative)
                .filter(Top40Initiative.reporting_cycle_id == cycle_id)
                .filter(
                    or_(
                        Top40Initiative.impact_health_flag == None,
                        ~Top40Initiative.impact_health_flag.like('%Not Launched%')
                    )
                )
                .update(
                    {"impact_health_flag": None, "impact_summary": None},
                    synchronize_session=False,
                )
            )
            self.session.commit()
            return count
        except Exception:
            self.session.rollback()
            raise

    # ==================== Metric Definition Operations ====================

    def get_metrics_for_initiative(self, initiative_id: int) -> List[Top40Metric]:
        """Get all metric definitions for a specific initiative."""
        try:
            return (
                self.session.query(Top40Metric)
                .filter(Top40Metric.initiative_id == initiative_id)
                .order_by(Top40Metric.display_order, Top40Metric.id)
                .all()
            )
        except Exception:
            self.session.rollback()
            raise

    def create_metric(
        self,
        initiative_id: int,
        metric_name: str,
        baseline: Optional[str] = None,
        target: Optional[str] = None,
        expected_jan26: Optional[str] = None,
        actuals_jan26: Optional[str] = None,
        midas_metric_url: Optional[str] = None,
        midas_metric_id: Optional[str] = None,
        display_order: int = 0,
        aggregation_type: str = "latest",
        has_midas_metric: bool = True,
        unit_type: Optional[str] = None,
        reporting_cycle_id: Optional[int] = None,
    ) -> Top40Metric:
        """Create a new metric definition for an initiative."""
        metric = Top40Metric(
            initiative_id=initiative_id,
            metric_name=metric_name,
            baseline=baseline,
            target=target,
            expected_jan26=expected_jan26,
            actuals_jan26=actuals_jan26,
            midas_metric_url=midas_metric_url,
            midas_metric_id=midas_metric_id,
            display_order=display_order,
            aggregation_type=aggregation_type,
            has_midas_metric=has_midas_metric,
            unit_type=unit_type,
            reporting_cycle_id=reporting_cycle_id,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        try:
            self.session.add(metric)
            self.session.commit()
            return metric  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def update_metric(
        self,
        metric_id: int,
        updates: Dict[str, Any],
    ) -> Optional[Top40Metric]:
        """Update a metric definition."""
        try:
            metric = (
                self.session.query(Top40Metric)
                .filter(Top40Metric.id == metric_id)
                .first()
            )
            if not metric:
                return None

            for key, value in updates.items():
                if hasattr(metric, key):
                    setattr(metric, key, value)

            metric.updated_at = datetime.utcnow()
            self.session.commit()
            return metric  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def get_metric_by_id_and_initiative(
        self,
        metric_id: int,
        initiative_id: int,
    ) -> Optional[Top40Metric]:
        """Get a metric definition by its primary key, scoped to an initiative."""
        try:
            return (
                self.session.query(Top40Metric)
                .filter(
                    Top40Metric.id == metric_id,
                    Top40Metric.initiative_id == initiative_id,
                )
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_metric_by_initiative_and_name(
        self,
        initiative_id: int,
        metric_name: str,
    ) -> Optional[Top40Metric]:
        """Get a metric by initiative ID and exact metric name."""
        try:
            return (
                self.session.query(Top40Metric)
                .filter(
                    Top40Metric.initiative_id == initiative_id,
                    Top40Metric.metric_name == metric_name,
                )
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_metrics_with_midas_url(self) -> List[Top40Metric]:
        """Get all metric definitions that have a valid Midas URL (for scheduled refresh)."""
        try:
            return (
                self.session.query(Top40Metric)
                .filter(Top40Metric.midas_metric_url.isnot(None))
                .filter(Top40Metric.midas_metric_url != "")
                .all()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_all_midas_metric_urls(self) -> List[str]:
        """Get all unique Midas metric URLs from the database."""
        try:
            results = (
                self.session.query(Top40Metric.midas_metric_url)
                .filter(Top40Metric.midas_metric_url.isnot(None))
                .filter(Top40Metric.midas_metric_url != "")
                .distinct()
                .all()
            )
            return [r[0] for r in results]
        except Exception:
            self.session.rollback()
            raise

    def get_metrics_by_midas_url(self, midas_url: str) -> List[Top40Metric]:
        """Get all metric definitions with a specific Midas URL."""
        try:
            return (
                self.session.query(Top40Metric)
                .filter(Top40Metric.midas_metric_url == midas_url)
                .all()
            )
        except Exception:
            self.session.rollback()
            raise

    def update_metric_with_revision_tracking(
        self,
        metric_id: int,
        updates: Dict[str, Any],
        username: str,
    ) -> Optional[Top40Metric]:
        """
        Update a metric definition with revision tracking for baseline and target.

        Captures original values on first revision; updates revised_at and revised_by
        timestamps accordingly.
        """
        try:
            metric = (
                self.session.query(Top40Metric)
                .filter(Top40Metric.id == metric_id)
                .first()
            )
            if not metric:
                return None

            now = datetime.utcnow()

            if "baseline" in updates and updates["baseline"] != metric.baseline:
                if metric.original_baseline is None:
                    metric.original_baseline = metric.baseline
                metric.baseline = updates["baseline"]
                metric.baseline_revised_at = now
                metric.baseline_revised_by = username

            if "target" in updates and updates["target"] != metric.target:
                if metric.original_target is None:
                    metric.original_target = metric.target
                metric.target = updates["target"]
                metric.target_revised_at = now
                metric.target_revised_by = username

            if "midas_metric_url" in updates:
                metric.midas_metric_url = updates["midas_metric_url"]
                from app.apps.non_chat.top40 import Top40Service
                metric.midas_metric_id = Top40Service.extract_metric_id_from_url(
                    updates["midas_metric_url"]
                )

            simple_fields = {
                "metric_name",
                "expected_jan26",
                "aggregation_type",
                "has_midas_metric",
                "unit_type",
            }
            for field in simple_fields:
                if field in updates:
                    setattr(metric, field, updates[field])

            metric.updated_at = now
            self.session.commit()
            return metric  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def update_metrics_by_midas_url(
        self,
        midas_metric_url: str,
        baseline: Optional[str] = None,
        actuals_jan26: Optional[str] = None,
    ) -> int:
        """
        Update all metric definitions matching a Midas URL with fetched values.

        Used during the legacy write-back path (actuals_jan26 column).
        Returns the number of rows updated.
        """
        if not midas_metric_url:
            return 0
        try:
            metrics = self.get_metrics_by_midas_url(midas_metric_url)
            count = 0
            for metric in metrics:
                if baseline is not None:
                    metric.baseline = baseline
                if actuals_jan26 is not None:
                    metric.actuals_jan26 = actuals_jan26
                metric.updated_at = datetime.utcnow()
                count += 1
            if count > 0:
                self.session.commit()
            return count
        except Exception:
            self.session.rollback()
            raise

    def bulk_update_midas_live_data(
        self,
        updates: List[Dict[str, Any]],
    ) -> int:
        """
        Bulk update metric definitions with Midas live data, setting is_live=True.

        Each metric is updated in its own transaction to ensure one failure
        doesn't block others from updating.

        Args:
            updates: List of dicts with keys ``id``, ``baseline``, ``actuals_jan26``.

        Returns:
            Number of metrics successfully updated.
        """
        count = 0
        failed = []

        for update in updates:
            try:
                metric = (
                    self.session.query(Top40Metric)
                    .filter(Top40Metric.id == update["id"])
                    .first()
                )
                if metric:
                    # Only set baseline if it hasn't been manually set (preserve admin changes)
                    if update.get("baseline") and metric.baseline is None:
                        # Truncate to fit VARCHAR(100) limit for legacy field
                        baseline_value = update["baseline"]
                        if len(baseline_value) > 100:
                            logger.warning(
                                f"Truncating baseline for metric {metric.id} from {len(baseline_value)} chars"
                            )
                            baseline_value = baseline_value[:97] + "..."
                        metric.baseline = baseline_value
                    if update.get("actuals_jan26"):
                        # Truncate to fit VARCHAR(100) limit for legacy field
                        actuals_value = update["actuals_jan26"]
                        if len(actuals_value) > 100:
                            logger.warning(
                                f"Truncating actuals_jan26 for metric {metric.id} from {len(actuals_value)} chars"
                            )
                            actuals_value = actuals_value[:97] + "..."
                        metric.actuals_jan26 = actuals_value
                    metric.is_live = True
                    metric.updated_at = datetime.utcnow()

                    # Commit each metric individually to isolate failures
                    self.session.commit()
                    count += 1
            except Exception as e:
                # Rollback this metric's changes but continue with others
                self.session.rollback()
                failed.append({"metric_id": update["id"], "error": str(e)})
                logger.error(
                    f"Failed to update metric {update['id']}: {e}",
                    exc_info=True
                )

        if failed:
            logger.warning(
                f"Failed to update {len(failed)} out of {len(updates)} metrics: "
                f"{[f['metric_id'] for f in failed]}"
            )

        return count

    # ==================== Period-Based Success Metric Operations ====================

    def get_monthly_actuals(
        self,
        initiative_id: int,
        metric_id: int,
        cycle_id: Optional[int] = None,
    ) -> List[Top40SuccessMetric]:
        """
        Return all period rows for a metric within a cycle, ordered by period ASC.

        If ``cycle_id`` is None the active cycle is used implicitly by callers who
        already resolved it.
        """
        try:
            query = self.session.query(Top40SuccessMetric).filter(
                Top40SuccessMetric.initiative_id == initiative_id,
                Top40SuccessMetric.metric_id == metric_id,
            )
            if cycle_id is not None:
                query = query.filter(Top40SuccessMetric.reporting_cycle_id == cycle_id)
            return query.order_by(Top40SuccessMetric.period).all()
        except Exception:
            self.session.rollback()
            raise

    def get_monthly_actuals_bulk(
        self,
        initiative_ids: List[int],
        cycle_id: int,
    ) -> Dict[int, Dict[int, List[Top40SuccessMetric]]]:
        """
        Fetch all period rows for a list of initiatives in a single query.

        Returns a nested dict: ``{initiative_id: {metric_id: [rows ordered by period]}}``.
        """
        try:
            rows = (
                self.session.query(Top40SuccessMetric)
                .filter(
                    Top40SuccessMetric.initiative_id.in_(initiative_ids),
                    Top40SuccessMetric.reporting_cycle_id == cycle_id,
                )
                .order_by(Top40SuccessMetric.initiative_id, Top40SuccessMetric.metric_id, Top40SuccessMetric.period)
                .all()
            )

            result: Dict[int, Dict[int, List[Top40SuccessMetric]]] = {}
            for row in rows:
                initiative_bucket = result.setdefault(row.initiative_id, {})
                initiative_bucket.setdefault(row.metric_id, []).append(row)
            return result
        except Exception:
            self.session.rollback()
            raise

    def upsert_success_metric(
        self,
        initiative_id: int,
        metric_id: int,
        reporting_cycle_id: int,
        period: str,
        expected_value: Optional[float] = None,
        actual_value: Optional[float] = None,
        actual_formatted: Optional[str] = None,
        expected_formatted: Optional[str] = None,
        source: str = "manual",
        clear_expected: bool = False,
        dimension_actuals: Optional[list] = None,
        dimension_actuals_per_url: Optional[dict] = None,
    ) -> Top40SuccessMetric:
        """
        Upsert a period row for a metric (insert or update by unique key).

        The unique key is (initiative_id, metric_id, period).

        ``clear_expected=True`` explicitly sets expected_value / expected_formatted to
        NULL even though their Python value is None.  Use this when the caller
        intentionally wants to erase the expected value (e.g. blank input from the
        edit form), as opposed to simply not providing it.
        """
        try:
            row = (
                self.session.query(Top40SuccessMetric)
                .filter(
                    Top40SuccessMetric.initiative_id == initiative_id,
                    Top40SuccessMetric.metric_id == metric_id,
                    Top40SuccessMetric.period == period,
                )
                .first()
            )

            if row:
                if clear_expected:
                    row.expected_value = None
                    row.expected_formatted = None
                elif expected_value is not None:
                    row.expected_value = expected_value
                    row.expected_formatted = expected_formatted
                # Feature 3: never overwrite a manually-entered actual with Midas data.
                # Admins can clear a manual entry by submitting actualValue=null, which
                # sets source back to the caller's value.
                midas_overwriting_manual = (
                    source == "midas" and getattr(row, "source", None) == "manual"
                )
                if actual_value is not None and not midas_overwriting_manual:
                    row.actual_value = actual_value
                    # source tracks the origin of the actual value — only update it
                    # when actual_value itself is being written (prevents Midas sync
                    # from flipping source to "midas" on rows where only expected_value
                    # was manually set via PATCH).
                    row.source = source
                    # For Midas rows clear any stale pre-computed formatted string so
                    # the API always recomputes it live from actual_value + unit_type.
                    # Manual rows keep their explicit actual_formatted intact.
                    if source == "midas":
                        row.actual_formatted = None
                elif actual_formatted is not None and not midas_overwriting_manual:
                    row.actual_formatted = actual_formatted
                    if source == "midas":
                        row.source = source
                # dimension_actuals: for Midas saves, None means "skip" (leave unchanged).
                # For manual saves, always write the value — None clears stale Midas data.
                if (dimension_actuals is not None or source == "manual") and not midas_overwriting_manual:
                    row.dimension_actuals = dimension_actuals
                # dimension_actuals_per_url is for multiple Midas URLs (Phase 3)
                if dimension_actuals_per_url is not None and not midas_overwriting_manual:
                    row.dimension_actuals_per_url = dimension_actuals_per_url
                    # Flag as modified for SQLAlchemy to detect JSONB mutation
                    from sqlalchemy.orm.attributes import flag_modified
                    flag_modified(row, "dimension_actuals_per_url")
                row.updated_at = datetime.utcnow()
            else:
                row = Top40SuccessMetric(
                    initiative_id=initiative_id,
                    metric_id=metric_id,
                    reporting_cycle_id=reporting_cycle_id,
                    period=period,
                    expected_value=expected_value,
                    actual_value=actual_value,
                    actual_formatted=actual_formatted,
                    expected_formatted=expected_formatted,
                    source=source,
                    dimension_actuals=dimension_actuals,
                    dimension_actuals_per_url=dimension_actuals_per_url,
                )
                self.session.add(row)

            self.session.commit()
            return row  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def upsert_success_metrics_bulk(
        self,
        rows: List[Dict[str, Any]],
    ) -> int:
        """
        Bulk upsert period rows for Midas write-back.

        Each dict in ``rows`` must contain:
          ``initiative_id``, ``metric_id``, ``reporting_cycle_id``, ``period``,
          and any subset of value/formatted fields.

        Returns the total number of rows written.
        """
        count = 0
        for row_data in rows:
            self.upsert_success_metric(**row_data)
            count += 1
        return count

    # ==================== Snapshot Operations ====================

    def create_snapshot(
        self,
        reporting_cycle_id: int,
        snapshot_type: str,
        data: Dict[str, Any],
        taken_by: Optional[str] = None,
    ) -> Top40MetricsSnapshot:
        """
        Persist a point-in-time snapshot of the full Top40 state.

        ``data`` should be the serialised initiatives + metrics payload.
        ``taken_by`` is None for cron-triggered snapshots and a username for manual ones.
        """
        import pytz as _pytz
        from datetime import datetime as _dt
        _sgt = _pytz.timezone('Asia/Singapore')
        snapshot = Top40MetricsSnapshot(
            reporting_cycle_id=reporting_cycle_id,
            snapshot_type=snapshot_type,
            snapshot_date=_dt.now(_sgt).date(),
            taken_by=taken_by,
            data=data,
        )
        try:
            self.session.add(snapshot)
            self.session.commit()
            return snapshot  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def get_snapshots(self, cycle_id: int) -> List[Top40MetricsSnapshot]:
        """Return all snapshots for a cycle, most recent first."""
        try:
            return (
                self.session.query(Top40MetricsSnapshot)
                .filter(Top40MetricsSnapshot.reporting_cycle_id == cycle_id)
                .order_by(desc(Top40MetricsSnapshot.snapshot_date), desc(Top40MetricsSnapshot.id))
                .all()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_snapshot(self, snapshot_id: int) -> Optional[Top40MetricsSnapshot]:
        """Return a single snapshot by primary key."""
        try:
            return (
                self.session.query(Top40MetricsSnapshot)
                .filter(Top40MetricsSnapshot.id == snapshot_id)
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_prev_period_snapshot(
        self,
        cycle_id: int,
        prev_period: str,
    ) -> Optional[Top40MetricsSnapshot]:
        """Return the most recent snapshot whose data period matches prev_period.

        Snapshots are taken *after* a period ends (e.g. Feb data is captured in
        March/April), so filtering by ``created_at`` window is incorrect.  The
        right filter is the ``data->>'period'`` JSONB field which records the
        period the snapshot represents.

        Args:
            cycle_id: Active reporting cycle ID.
            prev_period: Period string 'YYYY-MM' to match against data->>'period'.

        Returns:
            The most recent matching snapshot, or None if none exists.
        """
        from sqlalchemy import cast
        from sqlalchemy.dialects.postgresql import JSONB
        try:
            return (
                self.session.query(Top40MetricsSnapshot)
                .filter(
                    Top40MetricsSnapshot.reporting_cycle_id == cycle_id,
                    Top40MetricsSnapshot.data["period"].astext == prev_period,
                )
                .order_by(desc(Top40MetricsSnapshot.created_at))
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    # ==================== Midas Dimensions ====================

    def update_metric_dimensions(
        self,
        metric_id: int,
        initiative_id: int,
        dimensions: Optional[List[Dict[str, Any]]],
    ) -> Optional[Top40Metric]:
        """
        Atomically replace ``midas_dimensions`` on a metric row.

        Pass ``None`` or ``[]`` to clear the field (sets it to NULL).
        """
        try:
            metric = (
                self.session.query(Top40Metric)
                .filter(
                    Top40Metric.id == metric_id,
                    Top40Metric.initiative_id == initiative_id,
                )
                .first()
            )
            if not metric:
                return None
            metric.midas_dimensions = dimensions if dimensions else None
            metric.updated_at = datetime.utcnow()
            self.session.commit()
            self.session.refresh(metric)
            return metric
        except Exception:
            self.session.rollback()
            raise

    # ==================== Multiple Midas URLs ====================

    def update_midas_urls(
        self,
        metric_id: int,
        initiative_id: int,
        primary_url: Optional[str] = None,
        secondary_url: Optional[str] = None,
        allow_multiple: Optional[bool] = None,
    ) -> Optional[Top40Metric]:
        """
        Update Midas URLs for a metric.

        Args:
            metric_id: Metric ID
            initiative_id: Initiative ID (for scoping)
            primary_url: New primary URL (optional)
            secondary_url: New secondary URL (optional, can be None to clear)
            allow_multiple: Update allow_multiple_midas_urls flag (optional)

        Returns:
            Updated Top40Metric or None if not found
        """
        try:
            metric = (
                self.session.query(Top40Metric)
                .filter(
                    Top40Metric.id == metric_id,
                    Top40Metric.initiative_id == initiative_id,
                )
                .first()
            )
            if not metric:
                return None

            if primary_url is not None:
                metric.midas_metric_url = primary_url
                # Extract metric ID from primary URL (second-to-last segment before /definition)
                # URL format: https://metrics.example.com/metrics/{metric_id}/definition
                if primary_url:
                    url_parts = primary_url.rstrip('/').split('/')
                    # Get the segment before 'definition' or last segment if no 'definition'
                    metric.midas_metric_id = url_parts[-2] if len(url_parts) >= 2 and url_parts[-1] == 'definition' else url_parts[-1]
                else:
                    metric.midas_metric_id = None

            if secondary_url is not None:
                metric.midas_secondary_url = secondary_url
                # Extract metric ID from secondary URL (second-to-last segment before /definition)
                # URL format: https://metrics.example.com/metrics/{metric_id}/definition
                if secondary_url:
                    url_parts = secondary_url.rstrip('/').split('/')
                    # Get the segment before 'definition' or last segment if no 'definition'
                    metric.midas_secondary_metric_id = url_parts[-2] if len(url_parts) >= 2 and url_parts[-1] == 'definition' else url_parts[-1]
                else:
                    metric.midas_secondary_metric_id = None

            if allow_multiple is not None:
                metric.allow_multiple_midas_urls = allow_multiple

            metric.updated_at = datetime.utcnow()
            self.session.commit()
            self.session.refresh(metric)
            return metric
        except Exception:
            self.session.rollback()
            raise

    def update_midas_dimensions_per_url(
        self,
        metric_id: int,
        initiative_id: int,
        url_type: str,
        dimensions: Optional[List[Dict[str, Any]]],
        dimension_filters: Optional[Dict[str, Any]] = None,
    ) -> Optional[Top40Metric]:
        """
        Update dimensions for a specific URL (primary or secondary).

        Args:
            metric_id: Metric ID
            initiative_id: Initiative ID (for scoping)
            url_type: "primary" or "secondary"
            dimensions: List of dimension items [{"key": str, "displayOrder": int}]
            dimension_filters: Filter conditions applied to Midas calls

        Returns:
            Updated Top40Metric or None if not found

        Raises:
            ValueError: If url_type is invalid or secondary URL doesn't exist
        """
        if url_type not in ("primary", "secondary"):
            raise ValueError(f"Invalid url_type: {url_type}. Must be 'primary' or 'secondary'")

        try:
            metric = (
                self.session.query(Top40Metric)
                .filter(
                    Top40Metric.id == metric_id,
                    Top40Metric.initiative_id == initiative_id,
                )
                .first()
            )
            if not metric:
                return None

            # Validate secondary URL exists if updating secondary dimensions
            if url_type == "secondary" and not metric.midas_secondary_url:
                raise ValueError("Cannot configure secondary dimensions: no secondary URL set")

            # Initialize per-URL structure if needed
            if metric.midas_dimensions_per_url is None:
                metric.midas_dimensions_per_url = {}
            elif not isinstance(metric.midas_dimensions_per_url, dict):
                metric.midas_dimensions_per_url = {}

            # Update the specific URL's dimensions
            metric.midas_dimensions_per_url[url_type] = {
                "dimensions": dimensions if dimensions else [],
                "dimensionFilters": dimension_filters or {},
            }

            # IMPORTANT: Flag as modified for SQLAlchemy to detect JSONB mutation
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(metric, "midas_dimensions_per_url")

            metric.updated_at = datetime.utcnow()
            self.session.commit()
            self.session.refresh(metric)
            return metric
        except Exception:
            self.session.rollback()
            raise

    def update_midas_config_for_initiative(
        self,
        initiative_id: int,
        allow_multiple: bool,
    ) -> int:
        """
        Update allow_multiple_midas_urls for all metrics in an initiative.

        Used when admin enables/disables feature at initiative level.

        Args:
            initiative_id: Initiative ID
            allow_multiple: New value

        Returns:
            Number of metrics updated
        """
        try:
            count = (
                self.session.query(Top40Metric)
                .filter(Top40Metric.initiative_id == initiative_id)
                .update(
                    {"allow_multiple_midas_urls": allow_multiple},
                    synchronize_session=False,
                )
            )
            self.session.commit()
            return count
        except Exception:
            self.session.rollback()
            raise

    # ==================== Legacy / Compatibility Methods ====================
    # These support the existing actuals_jan26 / expected_jan26 write-back paths
    # and will be removed once the frontend migration is complete.

    def bulk_update_metrics_from_midas(
        self,
        metric_updates: List[Dict[str, Any]],
    ) -> int:
        """
        Bulk update metric definitions with Midas data (legacy path).

        Args:
            metric_updates: List of dicts with {id, actuals_jan26, baseline}

        Returns:
            Number of metrics updated.
        """
        try:
            count = 0
            for update in metric_updates:
                metric = (
                    self.session.query(Top40Metric)
                    .filter(Top40Metric.id == update["id"])
                    .first()
                )
                if metric:
                    if "actuals_jan26" in update:
                        metric.actuals_jan26 = update["actuals_jan26"]
                    if "baseline" in update:
                        metric.baseline = update["baseline"]
                    metric.updated_at = datetime.utcnow()
                    count += 1

            self.session.commit()
            return count
        except Exception:
            self.session.rollback()
            raise

    # ==================== Notification Config Operations ====================

    def get_notification_config(self) -> Optional[NotificationConfig]:
        """
        Get the notification configuration (single-row table).

        Returns the only row (id=1) from topx_notification_config table.
        """
        try:
            return (
                self.session.query(NotificationConfig)
                .filter(NotificationConfig.id == 1)
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def update_notification_config(
        self,
        monthly_refresh_day: int,
        deadline_day: int,
        reminder_days_7: bool,
        reminder_days_3: bool,
        reminder_days_1: bool,
        reminder_day_of: bool,
        updated_by: str,
        slack_enabled: Optional[bool] = None,
        slack_admin_channel_id: Optional[str] = None,
        slack_reminder_channel_id: Optional[str] = None,
        slack_template_reminder: Optional[str] = None,
        slack_template_snapshot: Optional[str] = None,
    ) -> NotificationConfig:
        """
        Update the notification configuration.

        Args:
            monthly_refresh_day: Day of month when data clears and entry window opens (1-28)
            deadline_day: Day of month for deadline (1-28)
            reminder_days_7: Enable 7-day reminder
            reminder_days_3: Enable 3-day reminder
            reminder_days_1: Enable 1-day reminder
            reminder_day_of: Enable day-of reminder
            updated_by: Username/email of admin making the change
            slack_enabled: Enable/disable Slack notifications
            slack_admin_channel_id: Slack channel ID for admin notifications/snapshots (e.g., 'C09GG68SAM9')
            slack_reminder_channel_id: Slack channel ID for all reminders - manual and scheduled (e.g., 'C01234ABCDE')
            slack_template_reminder: Template for reminder messages with placeholders
            slack_template_snapshot: Template for snapshot notifications with placeholders

        Returns:
            Updated NotificationConfig instance

        Raises:
            ValueError: If validation fails
        """
        if not (1 <= monthly_refresh_day <= 28):
            raise ValueError("monthly_refresh_day must be between 1 and 28")
        if not (1 <= deadline_day <= 28):
            raise ValueError("deadline_day must be between 1 and 28")
        if deadline_day <= monthly_refresh_day:
            raise ValueError(f"deadline_day ({deadline_day}) must be greater than monthly_refresh_day ({monthly_refresh_day})")

        try:
            config = self.get_notification_config()
            if not config:
                # Create default config if it doesn't exist
                config = NotificationConfig(
                    id=1,
                    monthly_refresh_day=monthly_refresh_day,
                    deadline_day=deadline_day,
                    reminder_days_7=reminder_days_7,
                    reminder_days_3=reminder_days_3,
                    reminder_days_1=reminder_days_1,
                    reminder_day_of=reminder_day_of,
                    updated_by=updated_by,
                )
                self.session.add(config)
            else:
                # Update existing config
                config.monthly_refresh_day = monthly_refresh_day
                config.deadline_day = deadline_day
                config.reminder_days_7 = reminder_days_7
                config.reminder_days_3 = reminder_days_3
                config.reminder_days_1 = reminder_days_1
                config.reminder_day_of = reminder_day_of
                # Update Slack fields if provided
                if slack_enabled is not None:
                    config.slack_enabled = slack_enabled
                if slack_admin_channel_id is not None:
                    config.slack_admin_channel_id = slack_admin_channel_id
                if slack_reminder_channel_id is not None:
                    config.slack_reminder_channel_id = slack_reminder_channel_id
                if slack_template_reminder is not None:
                    config.slack_template_reminder = slack_template_reminder
                if slack_template_snapshot is not None:
                    config.slack_template_snapshot = slack_template_snapshot
                config.updated_at = datetime.utcnow()
                config.updated_by = updated_by

            self.session.commit()
            return config
        except Exception:
            self.session.rollback()
            raise

    def update_initiative_pa_email(self, initiative_id: int, pa_email: str) -> bool:
        """
        Update PA email for an initiative.

        Args:
            initiative_id: Initiative ID
            pa_email: PA email address

        Returns:
            True if updated successfully

        Raises:
            ValueError: If initiative not found
        """
        try:
            initiative = self.session.query(Top40Initiative).filter(
                Top40Initiative.id == initiative_id
            ).first()

            if not initiative:
                raise ValueError(f"Initiative with ID {initiative_id} not found")

            initiative.pa_email = pa_email
            initiative.updated_at = datetime.utcnow()
            self.session.commit()
            return True
        except Exception:
            self.session.rollback()
            raise

    def get_initiatives_by_ids(
        self, initiative_ids: List[int], cycle_id: int
    ) -> List[Top40Initiative]:
        """
        Get multiple initiatives by IDs for a specific cycle.

        Args:
            initiative_ids: List of initiative IDs
            cycle_id: Reporting cycle ID

        Returns:
            List of Top40Initiative objects
        """
        try:
            return (
                self.session.query(Top40Initiative)
                .filter(
                    Top40Initiative.id.in_(initiative_ids),
                    Top40Initiative.reporting_cycle_id == cycle_id,
                )
                .all()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_incomplete_initiatives(self, cycle_id: int) -> List[Top40Initiative]:
        """
        Get initiatives with missing Health Flag or Impact Summary for a cycle.
        Only includes initiatives with impact_tracking_state = 'Active'.
        Excludes 'Not Launched' initiatives - they are not yet live so reminders don't apply.

        Args:
            cycle_id: Reporting cycle ID

        Returns:
            List of incomplete initiatives that are actively tracked
        """
        try:
            from sqlalchemy import or_

            return (
                self.session.query(Top40Initiative)
                .filter(
                    Top40Initiative.reporting_cycle_id == cycle_id,
                    Top40Initiative.impact_tracking_state == "Active",  # Only active initiatives
                    ~Top40Initiative.impact_health_flag.like("%Not Launched%"),  # Exclude Not Launched
                    or_(
                        Top40Initiative.impact_health_flag.is_(None),
                        Top40Initiative.impact_health_flag == "Not Filled",
                        Top40Initiative.impact_summary.is_(None),
                        Top40Initiative.impact_summary == "",
                    ),
                )
                .all()
            )
        except Exception:
            self.session.rollback()
            raise

    # ==================== Data Cycle Config Operations ====================

    def get_data_cycle_config(self) -> Optional[DataCycleConfig]:
        """
        Get the data cycle configuration (single-row table).

        Returns the only row (id=1) from topx_data_cycle_config table.
        """
        try:
            return (
                self.session.query(DataCycleConfig)
                .filter(DataCycleConfig.id == 1)
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def update_data_cycle_config(
        self,
        monthly_refresh_day: int,
        deadline_day: int,
        updated_by: str,
    ) -> DataCycleConfig:
        """
        Update the data cycle configuration (simplified 2-field design).

        Args:
            monthly_refresh_day: Day of month when data clears and entry window opens (1-28)
            deadline_day: Reporting deadline day (1-28)
            updated_by: Username/email of admin making the change

        Returns:
            Updated DataCycleConfig instance

        Raises:
            ValueError: If validation fails
        """
        # Validate days are in range
        if not (1 <= monthly_refresh_day <= 28):
            raise ValueError("monthly_refresh_day must be between 1 and 28")
        if not (1 <= deadline_day <= 28):
            raise ValueError("deadline_day must be between 1 and 28")

        # Validate deadline > monthly_refresh_day
        if deadline_day <= monthly_refresh_day:
            raise ValueError(f"deadline_day ({deadline_day}) must be greater than monthly_refresh_day ({monthly_refresh_day})")

        try:
            config = self.get_data_cycle_config()
            if not config:
                # Create default config if it doesn't exist
                config = DataCycleConfig(
                    id=1,
                    monthly_refresh_day=monthly_refresh_day,
                    deadline_day=deadline_day,
                    updated_by=updated_by,
                )
                self.session.add(config)
            else:
                # Update existing config
                config.monthly_refresh_day = monthly_refresh_day
                config.deadline_day = deadline_day
                config.updated_at = datetime.utcnow()
                config.updated_by = updated_by

            self.session.commit()
            return config
        except Exception:
            self.session.rollback()
            raise

    # ==================== Newsletter Operations ====================

    def create_newsletter(
        self,
        cycle_id: int,
        period: str,
        html_content: Optional[str],
        sections_json: Optional[dict],
        announcement_text: Optional[str],
        generated_by: Optional[str],
    ) -> Top40Newsletter:
        newsletter = Top40Newsletter(
            reporting_cycle_id=cycle_id,
            period=period,
            status="draft",
            html_content=html_content,
            sections_json=sections_json,
            announcement_text=announcement_text,
            generated_by=generated_by,
        )
        self.session.add(newsletter)
        self.session.commit()
        self.session.refresh(newsletter)
        return newsletter

    def get_newsletters(self, cycle_id: int) -> List[Top40Newsletter]:
        """Return all newsletters for a cycle, newest first."""
        return (
            self.session.query(Top40Newsletter)
            .filter(Top40Newsletter.reporting_cycle_id == cycle_id)
            .order_by(desc(Top40Newsletter.created_at))
            .all()
        )

    def get_newsletter(self, newsletter_id: int) -> Optional[Top40Newsletter]:
        return (
            self.session.query(Top40Newsletter)
            .filter(Top40Newsletter.id == newsletter_id)
            .first()
        )

    def get_newsletter_by_period(self, cycle_id: int, period: str) -> Optional[Top40Newsletter]:
        """Return the most recent newsletter for a given period (for prior-month reference)."""
        return (
            self.session.query(Top40Newsletter)
            .filter(
                Top40Newsletter.reporting_cycle_id == cycle_id,
                Top40Newsletter.period == period,
            )
            .order_by(desc(Top40Newsletter.created_at))
            .first()
        )

    def update_newsletter(self, newsletter_id: int, **fields) -> Optional[Top40Newsletter]:
        newsletter = self.get_newsletter(newsletter_id)
        if newsletter is None:
            return None
        for key, value in fields.items():
            if hasattr(newsletter, key):
                setattr(newsletter, key, value)
        newsletter.updated_at = datetime.utcnow()
        self.session.commit()
        self.session.refresh(newsletter)
        return newsletter

    def get_review_calendar_entries(self, cycle_id: int) -> List[dict]:
        """Stub — returns empty list; calendar rows are manually edited via PATCH."""
        return []


# ---------------------------------------------------------------------------
# Page visit tracking
# ---------------------------------------------------------------------------

VISIT_DEBOUNCE_MINUTES = 30


def upsert_page_visit(db: Session, user_id: str) -> None:
    """Record a TopX page visit for the given user, with a 30-minute debounce.

    - First visit of the day: inserts a new row (visit_count=1).
    - Re-entry after >30 min (e.g. logout + re-login, returning from another page):
      increments visit_count and updates last_visited_at.
    - Quick refresh within 30 min: silently ignored.
    """
    today     = date.today()
    now       = datetime.now(timezone.utc)
    threshold = now - timedelta(minutes=VISIT_DEBOUNCE_MINUTES)

    existing = (
        db.query(TopXPageVisit)
        .filter(TopXPageVisit.user_id == user_id, TopXPageVisit.visit_date == today)
        .first()
    )

    if existing is None:
        db.add(TopXPageVisit(user_id=user_id, visit_date=today, visit_count=1, last_visited_at=now))
        db.commit()
    elif existing.last_visited_at < threshold:
        existing.visit_count    += 1
        existing.last_visited_at = now
        db.commit()


# ---------------------------------------------------------------------------
# Re-knew knowledge document repository
# ---------------------------------------------------------------------------

class TopXKnowledgeDocRepository:
    """CRUD and cache management for Re-knew's curated Google Drive documents."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    def get_all(self) -> List[TopXKnowledgeDoc]:
        """Return all registered docs ordered by id."""
        return self.db.query(TopXKnowledgeDoc).order_by(TopXKnowledgeDoc.id).all()

    def get_active(self) -> List[TopXKnowledgeDoc]:
        """Return all active docs (is_active=True) with non-null extracted text."""
        return (
            self.db.query(TopXKnowledgeDoc)
            .filter(TopXKnowledgeDoc.is_active == True, TopXKnowledgeDoc.extracted_text.isnot(None))  # noqa: E712
            .order_by(TopXKnowledgeDoc.id)
            .all()
        )

    def get_active_by_category(self, category: str) -> List[TopXKnowledgeDoc]:
        """Return active docs filtered by doc_category with non-null extracted text."""
        return (
            self.db.query(TopXKnowledgeDoc)
            .filter(
                TopXKnowledgeDoc.is_active == True,  # noqa: E712
                TopXKnowledgeDoc.extracted_text.isnot(None),
                TopXKnowledgeDoc.doc_category == category,
            )
            .order_by(TopXKnowledgeDoc.id)
            .all()
        )

    def get_by_id(self, doc_id: int) -> Optional[TopXKnowledgeDoc]:
        return self.db.query(TopXKnowledgeDoc).filter(TopXKnowledgeDoc.id == doc_id).first()

    def get_needing_refresh(self) -> List[TopXKnowledgeDoc]:
        """Return active docs that have never been fetched or whose cache is older than 24 hours."""
        from sqlalchemy import func, text as sa_text
        return (
            self.db.query(TopXKnowledgeDoc)
            .filter(
                TopXKnowledgeDoc.is_active == True,  # noqa: E712
                (
                    TopXKnowledgeDoc.last_fetched_at.is_(None)
                    | (
                        func.now() - TopXKnowledgeDoc.last_fetched_at
                        >= sa_text("interval '24 hours'")
                    )
                ),
            )
            .order_by(TopXKnowledgeDoc.id)
            .all()
        )

    # ------------------------------------------------------------------
    # Writes — admin CRUD
    # ------------------------------------------------------------------

    def create(
        self,
        drive_url: str,
        drive_file_id: str,
        drive_file_name: Optional[str],
        mime_type: Optional[str],
        web_view_link: Optional[str],
        anchor_user_id: Optional[str],
        max_chars: int = 30000,
        doc_category: str = "reference",
        created_by: Optional[str] = None,
    ) -> TopXKnowledgeDoc:
        doc = TopXKnowledgeDoc(
            drive_url=drive_url,
            drive_file_id=drive_file_id,
            drive_file_name=drive_file_name,
            mime_type=mime_type,
            web_view_link=web_view_link,
            anchor_user_id=anchor_user_id,
            max_chars=max_chars,
            doc_category=doc_category,
            is_active=True,
            created_by=created_by,
        )
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def patch(self, doc_id: int, updates: Dict[str, Any]) -> Optional[TopXKnowledgeDoc]:
        """Apply a partial update (is_active, max_chars)."""
        doc = self.get_by_id(doc_id)
        if doc is None:
            return None
        allowed = {"is_active", "max_chars"}
        for key, value in updates.items():
            if key in allowed:
                setattr(doc, key, value)
        doc.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def delete(self, doc_id: int) -> bool:
        doc = self.get_by_id(doc_id)
        if doc is None:
            return False
        self.db.delete(doc)
        self.db.commit()
        return True

    # ------------------------------------------------------------------
    # Writes — cache updates (called by knowledge_fetcher)
    # ------------------------------------------------------------------

    def update_cache(self, doc_id: int, extracted_text: str) -> None:
        """Persist successfully fetched text. Never called on failure."""
        doc = self.get_by_id(doc_id)
        if doc is None:
            return
        doc.extracted_text = extracted_text
        doc.token_estimate = len(extracted_text) // 4
        doc.last_fetched_at = datetime.now(timezone.utc)
        doc.last_fetch_status = "ok"
        doc.fetch_error = None
        doc.updated_at = datetime.now(timezone.utc)
        self.db.commit()

    def update_cache_error(self, doc_id: int, error: str) -> None:
        """Record a fetch failure. extracted_text is intentionally left unchanged."""
        doc = self.get_by_id(doc_id)
        if doc is None:
            return
        doc.last_fetched_at = datetime.now(timezone.utc)
        doc.last_fetch_status = "error"
        doc.fetch_error = error
        doc.updated_at = datetime.now(timezone.utc)
        self.db.commit()
