import logging
from datetime import datetime

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.storage.models import QualiSightAnalysis, QualiSightAnalysisFavorite

logger = logging.getLogger(__name__)


class QualiSightRepository:
    """Repository class for managing QualiSight analyses in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_analysis(
        self,
        analysis_id: str,
        user_id: str,
        name: str,
        description: str | None,
        filters: dict,
        analysis_types: list[str],
        input_records_count: int,
        filtered_records_count: int,
        results: dict,
    ) -> QualiSightAnalysis:
        """Create and persist a new QualiSight analysis."""
        entity = QualiSightAnalysis(
            analysis_id=analysis_id,
            user_id=user_id,
            name=name,
            description=description,
            filters=filters,
            analysis_types=analysis_types,
            input_records_count=input_records_count,
            filtered_records_count=filtered_records_count,
            results=results,
            created_at=datetime.utcnow(),  # noqa: DTZ003
            updated_at=datetime.utcnow(),  # noqa: DTZ003
        )
        try:
            self.session.add(entity)
            self.session.commit()
            self.session.refresh(entity)
            return entity  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def get_analysis(self, analysis_id: str, user_id: str) -> QualiSightAnalysis | None:
        """Get a single analysis owned by the user."""
        try:
            return (
                self.session.query(QualiSightAnalysis)
                .filter(QualiSightAnalysis.analysis_id == analysis_id)
                .filter(QualiSightAnalysis.user_id == user_id)
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def get_analysis_for_viewer(
        self,
        analysis_id: str,
        viewer_user_id: str,
        allow_public: bool = True,
    ) -> QualiSightAnalysis | None:
        """Get analysis for a viewer (owner or public analysis)."""
        try:
            entity = (
                self.session.query(QualiSightAnalysis)
                .filter(QualiSightAnalysis.analysis_id == analysis_id)
                .first()
            )
            if not entity:
                return None

            if entity.user_id == viewer_user_id:
                return entity

            if allow_public:
                metadata = ((entity.results or {}).get("_metadata") or {})
                if bool(metadata.get("is_public", False)):
                    return entity

            return None
        except Exception:
            self.session.rollback()
            raise

    def set_analysis_favorite(
        self,
        analysis_id: str,
        user_id: str,
        is_favorite: bool,
    ) -> bool:
        """Set per-user favorite flag for an analysis."""
        try:
            if is_favorite:
                existing = (
                    self.session.query(QualiSightAnalysisFavorite)
                    .filter(QualiSightAnalysisFavorite.analysis_id == analysis_id)
                    .filter(QualiSightAnalysisFavorite.user_id == user_id)
                    .first()
                )
                if not existing:
                    self.session.add(
                        QualiSightAnalysisFavorite(
                            analysis_id=analysis_id,
                            user_id=user_id,
                            created_at=datetime.utcnow(),  # noqa: DTZ003
                        ),
                    )
            else:
                (
                    self.session.query(QualiSightAnalysisFavorite)
                    .filter(QualiSightAnalysisFavorite.analysis_id == analysis_id)
                    .filter(QualiSightAnalysisFavorite.user_id == user_id)
                    .delete()
                )

            self.session.commit()
            return True
        except Exception:
            self.session.rollback()
            raise

    def get_favorite_analysis_ids(self, user_id: str) -> set[str]:
        """Get analysis IDs favorited by the given user."""
        try:
            rows = (
                self.session.query(QualiSightAnalysisFavorite.analysis_id)
                .filter(QualiSightAnalysisFavorite.user_id == user_id)
                .all()
            )
            return {row.analysis_id for row in rows}
        except Exception:
            self.session.rollback()
            raise

    def list_analyses(
        self,
        user_id: str,
        limit: int = 50,
        method: str | None = None,
    ) -> list[QualiSightAnalysis]:
        """List analyses for the user ordered by latest update, with optional status/method filters.

        status/method are stored inside the JSON results column under _execution, so filtering
        is performed in Python after fetching (avoids JSONB-specific SQL operators).
        """
        try:
            rows = (
                self.session.query(QualiSightAnalysis)
                .filter(QualiSightAnalysis.user_id == user_id)
                .order_by(desc(QualiSightAnalysis.updated_at))
                .all()
            )
            filtered = []
            for row in rows:
                execution = (row.results or {}).get("_execution") or {}
                # Explore/My Analyses should only surface completed analyses.
                current_status = execution.get("status", "COMPLETED")
                if current_status != "COMPLETED":
                    continue
                if method and execution.get("analysis_method") != method:
                    continue
                filtered.append(row)
            rows = filtered
            return rows[:limit]
        except Exception:
            self.session.rollback()
            raise

    def update_analysis_metadata(
        self,
        analysis_id: str,
        user_id: str,
        name: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        is_favorite: bool | None = None,
        is_public: bool | None = None,
    ) -> QualiSightAnalysis | None:
        """Update user-editable analysis metadata (name, description, tags, favorite, visibility)."""
        try:
            entity = (
                self.session.query(QualiSightAnalysis)
                .filter(QualiSightAnalysis.analysis_id == analysis_id)
                .filter(QualiSightAnalysis.user_id == user_id)
                .first()
            )
            if not entity:
                return None
            if name is not None:
                entity.name = name
            if description is not None:
                entity.description = description
            # Persist tags and is_favorite in the JSONB results under _metadata
            if tags is not None or is_favorite is not None or is_public is not None:
                results_payload = dict(entity.results or {})
                user_meta = dict(results_payload.get("_metadata") or {})
                if tags is not None:
                    user_meta["tags"] = tags
                if is_favorite is not None:
                    user_meta["is_favorite"] = is_favorite
                if is_public is not None:
                    user_meta["is_public"] = is_public
                results_payload["_metadata"] = user_meta
                entity.results = results_payload
            entity.updated_at = datetime.utcnow()  # noqa: DTZ003
            self.session.commit()
            self.session.refresh(entity)
            return entity
        except Exception:
            self.session.rollback()
            raise

    def list_explore_analyses(
        self,
        viewer_user_id: str,
        limit: int = 100,
        method: str | None = None,
        scope: str = "all",
    ) -> list[QualiSightAnalysis]:
        """List analyses for explore page: all public + own, own only, or own favorites."""
        try:
            rows = (
                self.session.query(QualiSightAnalysis)
                .order_by(desc(QualiSightAnalysis.updated_at))
                .all()
            )

            favorite_ids = self.get_favorite_analysis_ids(viewer_user_id)
            filtered: list[QualiSightAnalysis] = []
            for row in rows:
                execution = (row.results or {}).get("_execution") or {}
                metadata = (row.results or {}).get("_metadata") or {}
                is_owner = row.user_id == viewer_user_id
                is_public = bool(metadata.get("is_public", False))
                is_favorite = row.analysis_id in favorite_ids or (
                    is_owner and bool(metadata.get("is_favorite", False))
                )
                current_status = execution.get("status", "COMPLETED")

                # Explore/My Analyses should only surface completed analyses.
                if current_status != "COMPLETED":
                    continue
                if method and execution.get("analysis_method") != method:
                    continue

                if scope == "mine" and not is_owner:
                    continue
                is_visible = is_owner or is_public
                if scope == "all" and not is_visible:
                    continue
                if scope == "favorites" and not (is_favorite and is_visible):
                    continue

                filtered.append(row)

            return filtered[:limit]
        except Exception:
            self.session.rollback()
            raise

    def delete_analysis(self, analysis_id: str, user_id: str) -> bool:
        """Delete a user-owned analysis."""
        try:
            entity = (
                self.session.query(QualiSightAnalysis)
                .filter(QualiSightAnalysis.analysis_id == analysis_id)
                .filter(QualiSightAnalysis.user_id == user_id)
                .first()
            )
            if not entity:
                return False
            self.session.delete(entity)
            self.session.commit()
            return True
        except Exception:
            self.session.rollback()
            raise

    def update_analysis_processing_state(
        self,
        analysis_id: str,
        user_id: str,
        status: str,
        analysis_method: str | None = None,
        error_message: str | None = None,
        progress_percentage: float | None = None,
    ) -> QualiSightAnalysis | None:
        """Update async execution metadata for an analysis."""
        try:
            entity = (
                self.session.query(QualiSightAnalysis)
                .filter(QualiSightAnalysis.analysis_id == analysis_id)
                .filter(QualiSightAnalysis.user_id == user_id)
                .first()
            )
            if not entity:
                return None

            results_payload = dict(entity.results or {})
            execution = dict(results_payload.get("_execution") or {})
            execution["status"] = status
            if analysis_method is not None:
                execution["analysis_method"] = analysis_method
            if error_message is not None:
                execution["error_message"] = error_message
            if progress_percentage is not None:
                execution["progress_percentage"] = progress_percentage
            elif "progress_percentage" in execution and status in {"COMPLETED", "FAILED"}:
                execution.pop("progress_percentage", None)
            results_payload["_execution"] = execution

            entity.results = results_payload
            entity.updated_at = datetime.utcnow()  # noqa: DTZ003
            self.session.commit()
            self.session.refresh(entity)
            return entity
        except Exception:
            self.session.rollback()
            raise

    def finalize_analysis_results(
        self,
        analysis_id: str,
        user_id: str,
        analysis_types: list[str],
        input_records_count: int,
        filtered_records_count: int,
        results: dict,
        analysis_method: str,
    ) -> QualiSightAnalysis | None:
        """Persist final analysis payload and mark execution completed."""
        try:
            entity = (
                self.session.query(QualiSightAnalysis)
                .filter(QualiSightAnalysis.analysis_id == analysis_id)
                .filter(QualiSightAnalysis.user_id == user_id)
                .first()
            )
            if not entity:
                return None

            results_payload = dict(results or {})
            results_payload["_execution"] = {
                "status": "COMPLETED",
                "analysis_method": analysis_method,
                "error_message": None,
            }

            entity.analysis_types = analysis_types
            entity.input_records_count = input_records_count
            entity.filtered_records_count = filtered_records_count
            entity.results = results_payload
            entity.updated_at = datetime.utcnow()  # noqa: DTZ003
            self.session.commit()
            self.session.refresh(entity)
            return entity
        except Exception:
            self.session.rollback()
            raise
