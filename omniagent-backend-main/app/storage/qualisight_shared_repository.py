"""
Repository for QualiSight shared analyses.

Provides share link creation, lookup, and viewer tracking via ShareViewerMixin.
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.storage.models import QualiSightAnalysis, QualiSightSharedAnalysis
from app.storage.share_viewer_mixin import ShareViewerMixin

logger = logging.getLogger(__name__)


class QualiSightSharedRepository(ShareViewerMixin):
    """Repository for managing shared QualiSight analyses."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _get_share_type(self) -> str:
        """Return the share type for QualiSight shares."""
        return "qualisight"

    def create_shared_analysis(
        self,
        analysis_id: str,
        shared_by_user_id: str,
        expires_in_hours: int | None = None,
        allow_public_access: bool = True,
    ) -> QualiSightSharedAnalysis:
        """
        Create a new shared analysis with a unique share token.

        If the analysis is already published (expires_at = NULL),
        returns the existing shared analysis instead of creating a duplicate.
        """
        if expires_in_hours is None:
            existing_share = (
                self.session.query(QualiSightSharedAnalysis)
                .filter(
                    and_(
                        QualiSightSharedAnalysis.analysis_id == analysis_id,
                        QualiSightSharedAnalysis.expires_at.is_(None),
                    )
                )
                .first()
            )
            if existing_share:
                return existing_share

        share_token = str(uuid.uuid4())
        expires_at = None
        if expires_in_hours is not None:
            expires_at = datetime.utcnow() + timedelta(hours=expires_in_hours)

        shared_analysis = QualiSightSharedAnalysis(
            share_token=share_token,
            analysis_id=analysis_id,
            shared_by_user_id=shared_by_user_id,
            created_at=datetime.utcnow(),
            expires_at=expires_at,
            allow_public_access=allow_public_access,
            access_count=0,
        )

        try:
            self.session.add(shared_analysis)
            self.session.commit()
            self.session.refresh(shared_analysis)
            return shared_analysis
        except IntegrityError as e:
            self.session.rollback()
            raise ValueError(f"Failed to create shared analysis: {e!s}") from e

    def get_shared_analysis_by_token(
        self, share_token: str
    ) -> QualiSightSharedAnalysis | None:
        """Get a shared analysis by its share token."""
        return (
            self.session.query(QualiSightSharedAnalysis)
            .filter(QualiSightSharedAnalysis.share_token == share_token)
            .first()
        )

    def get_shared_analysis_with_details(
        self, share_token: str
    ) -> tuple[QualiSightSharedAnalysis, QualiSightAnalysis] | None:
        """Get shared analysis with full analysis details."""
        result = (
            self.session.query(QualiSightSharedAnalysis, QualiSightAnalysis)
            .join(
                QualiSightAnalysis,
                QualiSightSharedAnalysis.analysis_id == QualiSightAnalysis.analysis_id,
            )
            .filter(QualiSightSharedAnalysis.share_token == share_token)
            .first()
        )
        return result if result else None

    def increment_access_count(self, share_token: str) -> bool:
        """Increment the access count for a shared analysis."""
        try:
            shared_analysis = self.get_shared_analysis_by_token(share_token)
            if shared_analysis:
                shared_analysis.increment_access_count()
                self.session.commit()
                return True
            return False
        except Exception:
            self.session.rollback()
            return False

    def get_user_shared_analyses(
        self, user_id: str
    ) -> list[QualiSightSharedAnalysis]:
        """Get all shared analyses created by a specific user."""
        return (
            self.session.query(QualiSightSharedAnalysis)
            .filter(QualiSightSharedAnalysis.shared_by_user_id == user_id)
            .order_by(desc(QualiSightSharedAnalysis.created_at))
            .all()
        )

    def revoke_shared_analysis(self, share_token: str, user_id: str) -> bool:
        """Revoke a shared analysis (delete it) if the user owns it."""
        try:
            shared_analysis = (
                self.session.query(QualiSightSharedAnalysis)
                .filter(
                    and_(
                        QualiSightSharedAnalysis.share_token == share_token,
                        QualiSightSharedAnalysis.shared_by_user_id == user_id,
                    )
                )
                .first()
            )
            if shared_analysis:
                self.session.delete(shared_analysis)
                self.session.commit()
                return True
            return False
        except Exception:
            self.session.rollback()
            return False

    def is_analysis_shareable(self, analysis_id: str, user_id: str) -> bool:
        """Check if an analysis exists and belongs to the user (making it shareable)."""
        analysis = (
            self.session.query(QualiSightAnalysis)
            .filter(
                and_(
                    QualiSightAnalysis.analysis_id == analysis_id,
                    QualiSightAnalysis.user_id == user_id,
                )
            )
            .first()
        )
        return analysis is not None
