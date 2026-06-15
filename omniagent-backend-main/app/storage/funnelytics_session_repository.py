import logging
from datetime import datetime

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.storage.models import FunnelyticsSession

logger = logging.getLogger(__name__)


class FunnelyticsSessionRepository:
    """Repository class for managing Funnelytics analysis sessions in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_analysis(
        self,
        user_id: str,
        funnel_steps: dict,
        filters: dict,
        date_range: dict,
        query_results: dict,
        visualization_type: str = "sankey",
        metric_type: str = "users",
        current_partition: str = "Overall",
        ai_insights: str | None = None,
        query_name: str | None = None,
        description: str | None = None
    ) -> FunnelyticsSession:
        """Create a new Funnelytics analysis session."""
        analysis = FunnelyticsSession(
            user_id=user_id,
            query_name=query_name,
            description=description,
            funnel_steps=funnel_steps,
            filters=filters,
            date_range=date_range,
            query_results=query_results,
            visualization_type=visualization_type,
            metric_type=metric_type,
            current_partition=current_partition,
            ai_insights=ai_insights,
            created_at=datetime.utcnow(),  # noqa: DTZ003
            updated_at=datetime.utcnow(),  # noqa: DTZ003
            query_executed_at=datetime.utcnow(),  # noqa: DTZ003
            last_accessed_at=datetime.utcnow()  # noqa: DTZ003
        )

        try:
            self.session.add(analysis)
            self.session.commit()
            return analysis  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def get_analysis_by_id(self, analysis_id: int) -> FunnelyticsSession | None:
        """Get analysis by ID only. Use only in trusted contexts (e.g. shared visualization)."""
        return (
            self.session.query(FunnelyticsSession)
            .filter(FunnelyticsSession.id == analysis_id)
            .first()
        )

    def get_analysis(self, analysis_id: int, user_id: str) -> FunnelyticsSession | None:
        """Get analysis by ID for a specific user (security: user isolation) and update last_accessed_at."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if analysis:
                # Update last accessed time
                analysis.last_accessed_at = datetime.utcnow()  # noqa: DTZ003
                self.session.commit()

            return analysis
        except Exception:
            self.session.rollback()
            raise

    def update_visualization_state(
        self,
        analysis_id: int,
        user_id: str,
        visualization_type: str | None = None,
        metric_type: str | None = None,
        current_partition: str | None = None
    ) -> FunnelyticsSession | None:
        """Update visualization state for an analysis (security: user isolation)."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if not analysis:
                return None

            if visualization_type is not None:
                analysis.visualization_type = visualization_type
            if metric_type is not None:
                analysis.metric_type = metric_type
            if current_partition is not None:
                analysis.current_partition = current_partition

            analysis.last_accessed_at = datetime.utcnow()  # noqa: DTZ003
            analysis.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return analysis  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def get_user_analyses(
        self,
        user_id: str,
        limit: int = 10
    ) -> list[FunnelyticsSession]:
        """Get recent analyses for a user."""
        try:
            return (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.user_id == user_id)
                .order_by(desc(FunnelyticsSession.created_at))
                .limit(limit)
                .all()
            )
        except Exception:
            self.session.rollback()
            raise

    def update_ai_insights(self, analysis_id: int, user_id: str, ai_insights: str) -> FunnelyticsSession | None:
        """Update AI insights for an analysis (security: user isolation)."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if not analysis:
                return None

            # Update AI insights and timestamps
            analysis.ai_insights = ai_insights
            analysis.last_accessed_at = datetime.utcnow()  # noqa: DTZ003
            analysis.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return analysis  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def delete_analysis(self, analysis_id: int, user_id: str) -> bool:
        """Delete an analysis by ID for a specific user (security: user isolation)."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if analysis:
                self.session.delete(analysis)
                self.session.commit()
                return True
            return False
        except Exception:
            self.session.rollback()
            raise

    def update_analysis_results(
        self,
        analysis_id: int,
        user_id: str,
        funnel_steps: dict,
        filters: dict,
        date_range: dict,
        query_results: dict,
        ai_insights: str | None = None,
        metric_type: str = "users",
        trend_line_results: dict | None = None,
        label_overrides: dict | None = None,
    ) -> FunnelyticsSession | None:
        """Update an existing analysis with new query results in-place (for edit-published flow)."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if not analysis:
                return None

            analysis.funnel_steps = funnel_steps
            analysis.filters = filters
            analysis.date_range = date_range
            analysis.query_results = query_results
            analysis.ai_insights = ai_insights
            analysis.metric_type = metric_type
            analysis.current_partition = "Overall"
            analysis.trend_line_results = trend_line_results
            analysis.label_overrides = label_overrides
            analysis.query_executed_at = datetime.utcnow()  # noqa: DTZ003
            analysis.last_accessed_at = datetime.utcnow()  # noqa: DTZ003
            analysis.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return analysis  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def update_query_name(self, analysis_id: int, user_id: str, query_name: str) -> FunnelyticsSession | None:
        """Update the name of a query (security: user isolation)."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if not analysis:
                return None

            # Update query name and timestamp
            analysis.query_name = query_name.strip() if query_name else None
            analysis.last_accessed_at = datetime.utcnow()  # noqa: DTZ003
            analysis.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return analysis  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def update_description(self, analysis_id: int, user_id: str, description: str) -> FunnelyticsSession | None:
        """Update the description of a query (security: user isolation)."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if not analysis:
                return None

            # Update description and timestamp
            analysis.description = description.strip() if description else None
            analysis.last_accessed_at = datetime.utcnow()  # noqa: DTZ003
            analysis.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return analysis  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def is_analysis_shared(self, analysis_id: int, user_id: str) -> bool:
        """Check if an analysis has been shared."""
        from app.storage.models import FunnelyticsSharedAnalysis

        try:
            shared_analysis = (
                self.session.query(FunnelyticsSharedAnalysis)
                .join(FunnelyticsSession, FunnelyticsSharedAnalysis.analysis_id == FunnelyticsSession.id)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )
            return shared_analysis is not None
        except Exception:
            return False

    def clear_user_analyses(self, user_id: str, include_shared: bool = True) -> int:
        """Clear analyses for a specific user (security: user isolation).

        Args:
            user_id: The user whose analyses to clear
            include_shared: If False, only delete non-shared analyses
        """
        try:
            from app.storage.models import FunnelyticsSharedAnalysis

            # First, get the analyses we want to delete
            query = self.session.query(FunnelyticsSession).filter(FunnelyticsSession.user_id == user_id)

            if not include_shared:
                # Only delete analyses that are NOT shared
                # Get all shared analysis IDs first
                shared_analysis_ids = [
                    row.analysis_id for row in
                    self.session.query(FunnelyticsSharedAnalysis.analysis_id).all()
                ]

                logger.info(f"Found {len(shared_analysis_ids)} shared analyses to exclude: {shared_analysis_ids}")

                if shared_analysis_ids:
                    # Filter out shared analyses
                    query = query.filter(~FunnelyticsSession.id.in_(shared_analysis_ids))
                # If no shared analyses exist, no need to filter

            # Get the list of analysis IDs to delete
            analyses_to_delete = query.all()
            analysis_ids = [analysis.id for analysis in analyses_to_delete]

            if not analysis_ids:
                logger.info(f"No analyses found to delete for user {user_id} (include_shared={include_shared})")
                return 0

            logger.info(f"Found {len(analysis_ids)} analyses to delete for user {user_id} (include_shared={include_shared})")
            logger.debug(f"Analysis IDs to delete: {analysis_ids}")

            # Handle shared analyses deletion based on include_shared flag
            if include_shared:
                # Delete related shared analyses first to avoid foreign key constraint violations
                shared_analyses_deleted = (
                    self.session.query(FunnelyticsSharedAnalysis)
                    .filter(FunnelyticsSharedAnalysis.analysis_id.in_(analysis_ids))
                    .delete(synchronize_session=False)
                )
                if shared_analyses_deleted > 0:
                    logger.info(f"Deleted {shared_analyses_deleted} shared analyses before clearing funnelytics sessions")
                else:
                    logger.debug("No shared analyses found to delete")
            else:
                # When not including shared analyses, verify we're not about to delete any shared ones
                conflicting_shared = (
                    self.session.query(FunnelyticsSharedAnalysis.analysis_id)
                    .filter(FunnelyticsSharedAnalysis.analysis_id.in_(analysis_ids))
                    .all()
                )
                if conflicting_shared:
                    conflicting_ids = [row.analysis_id for row in conflicting_shared]
                    logger.error(f"ERROR: About to delete shared analyses when include_shared=False! IDs: {conflicting_ids}")
                    # Remove conflicting IDs from deletion list as a safety measure
                    analysis_ids = [aid for aid in analysis_ids if aid not in conflicting_ids]
                    logger.info(f"Filtered out {len(conflicting_ids)} shared analyses, remaining: {len(analysis_ids)} to delete")

            # Final check: make sure we still have analyses to delete
            if not analysis_ids:
                logger.info(f"No analyses remaining to delete for user {user_id} after filtering")
                return 0

            # Now delete the funnelytics sessions
            deleted_count = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id.in_(analysis_ids))
                .delete(synchronize_session=False)
            )

            self.session.commit()
            logger.info(f"Successfully deleted {deleted_count} funnelytics sessions for user {user_id}")
            return deleted_count
        except Exception:
            self.session.rollback()
            raise

    def cleanup_old_analyses(self, days_to_keep: int = 30) -> int:
        """Clean up analyses older than specified days."""
        cutoff_date = datetime.utcnow().replace(
            day=datetime.utcnow().day - days_to_keep
        )

        try:
            deleted_count = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.created_at < cutoff_date)
                .delete()
            )
            self.session.commit()
            return deleted_count
        except Exception:
            self.session.rollback()
            raise

    def update_trend_line_results(
        self,
        analysis_id: int,
        user_id: str,
        trend_line_results: dict
    ) -> FunnelyticsSession | None:
        """Update trend line results for an analysis (security: user isolation)."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if not analysis:
                return None

            # Update trend line results and timestamps
            analysis.trend_line_results = trend_line_results
            analysis.last_accessed_at = datetime.utcnow()  # noqa: DTZ003
            analysis.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return analysis  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def get_trend_line_results(self, analysis_id: int, user_id: str) -> dict | None:
        """Get trend line results for an analysis (security: user isolation)."""
        try:
            analysis = (
                self.session.query(FunnelyticsSession)
                .filter(FunnelyticsSession.id == analysis_id)
                .filter(FunnelyticsSession.user_id == user_id)
                .first()
            )

            if analysis:
                return analysis.trend_line_results
            return None
        except Exception:
            self.session.rollback()
            raise
