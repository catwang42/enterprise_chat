import logging
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import and_, desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.storage.models import FunnelyticsSession, FunnelyticsSharedAnalysis
from app.storage.share_viewer_mixin import ShareViewerMixin

logger = logging.getLogger(__name__)


class FunnelyticsSharedRepository(ShareViewerMixin):
    """Repository class for managing shared Funnelytics analyses."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _get_share_type(self) -> str:
        """Return the share type for Funnelytics shares."""
        return 'funnelytics'

    def create_shared_analysis(
        self,
        analysis_id: int,
        shared_by_user_id: str,
        expires_in_hours: Optional[int] = None,
        allow_public_access: bool = True
    ) -> FunnelyticsSharedAnalysis:
        """
        Create a new shared analysis with a unique share token.

        If the analysis is already published (expires_at = NULL),
        returns the existing shared analysis instead of creating a duplicate.
        """

        # Check if this analysis is already published (for permanent/public shares only)
        if expires_in_hours is None:
            existing_share = self.session.query(FunnelyticsSharedAnalysis).filter(
                and_(
                    FunnelyticsSharedAnalysis.analysis_id == analysis_id,
                    FunnelyticsSharedAnalysis.expires_at.is_(None)  # Published analyses have no expiration
                )
            ).first()

            if existing_share:
                # Analysis already published - return the existing share to prevent duplicates
                return existing_share

        # Generate a unique share token
        share_token = str(uuid.uuid4())

        # Calculate expiration date if specified
        expires_at = None
        if expires_in_hours is not None:
            expires_at = datetime.utcnow() + timedelta(hours=expires_in_hours)

        shared_analysis = FunnelyticsSharedAnalysis(
            share_token=share_token,
            analysis_id=analysis_id,
            shared_by_user_id=shared_by_user_id,
            created_at=datetime.utcnow(),
            expires_at=expires_at,
            allow_public_access=allow_public_access,
            access_count=0
        )

        try:
            self.session.add(shared_analysis)
            self.session.commit()
            self.session.refresh(shared_analysis)
            return shared_analysis
        except IntegrityError as e:
            self.session.rollback()
            raise ValueError(f"Failed to create shared analysis: {e!s}") from e

    def get_shared_analysis_by_token(self, share_token: str) -> Optional[FunnelyticsSharedAnalysis]:
        """Get a shared analysis by its share token."""
        return self.session.query(FunnelyticsSharedAnalysis).filter(
            FunnelyticsSharedAnalysis.share_token == share_token
        ).first()

    def get_shared_analysis_with_details(self, share_token: str) -> Optional[tuple[FunnelyticsSharedAnalysis, FunnelyticsSession]]:
        """Get shared analysis with full analysis details."""
        result = self.session.query(FunnelyticsSharedAnalysis, FunnelyticsSession).join(
            FunnelyticsSession, FunnelyticsSharedAnalysis.analysis_id == FunnelyticsSession.id
        ).filter(
            FunnelyticsSharedAnalysis.share_token == share_token
        ).first()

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

    def get_user_shared_analyses(self, user_id: str) -> List[FunnelyticsSharedAnalysis]:
        """Get all shared analyses created by a specific user."""
        return self.session.query(FunnelyticsSharedAnalysis).filter(
            FunnelyticsSharedAnalysis.shared_by_user_id == user_id
        ).order_by(desc(FunnelyticsSharedAnalysis.created_at)).all()

    def revoke_shared_analysis(self, share_token: str, user_id: str) -> bool:
        """Revoke a shared analysis (delete it) if the user owns it."""
        try:
            shared_analysis = self.session.query(FunnelyticsSharedAnalysis).filter(
                and_(
                    FunnelyticsSharedAnalysis.share_token == share_token,
                    FunnelyticsSharedAnalysis.shared_by_user_id == user_id
                )
            ).first()

            if shared_analysis:
                self.session.delete(shared_analysis)
                self.session.commit()
                return True
            return False
        except Exception:
            self.session.rollback()
            return False

    def cleanup_expired_shares(self) -> int:
        """Remove expired shared analyses. Returns count of deleted records."""
        try:
            expired_shares = self.session.query(FunnelyticsSharedAnalysis).filter(
                and_(
                    FunnelyticsSharedAnalysis.expires_at.isnot(None),
                    FunnelyticsSharedAnalysis.expires_at < datetime.utcnow()
                )
            ).all()

            count = len(expired_shares)
            for share in expired_shares:
                self.session.delete(share)

            self.session.commit()
            return count
        except Exception:
            self.session.rollback()
            return 0

    def is_analysis_shareable(self, analysis_id: int, user_id: str) -> bool:
        """Check if an analysis exists and belongs to the user (making it shareable)."""
        analysis = self.session.query(FunnelyticsSession).filter(
            and_(
                FunnelyticsSession.id == analysis_id,
                FunnelyticsSession.user_id == user_id
            )
        ).first()

        return analysis is not None

    def get_all_published_analyses(self) -> List[tuple[FunnelyticsSharedAnalysis, FunnelyticsSession]]:
        """
        Get all published analyses (shared analyses with no expiration).

        Published funnels are identified by expires_at = NULL.
        Returns shared analysis metadata joined with full analysis details.
        """
        results = self.session.query(FunnelyticsSharedAnalysis, FunnelyticsSession).join(
            FunnelyticsSession, FunnelyticsSharedAnalysis.analysis_id == FunnelyticsSession.id
        ).filter(
            FunnelyticsSharedAnalysis.expires_at.is_(None)  # Published funnels never expire
        ).order_by(
            desc(FunnelyticsSharedAnalysis.created_at)
        ).all()

        return results

    def cleanup_duplicate_published_analyses(self) -> int:
        """
        Clean up duplicate published analyses for the same analysis_id.

        For each analysis_id that has multiple published shares (expires_at = NULL),
        keeps only the oldest one and deletes the rest.

        Returns:
            Number of duplicate records deleted.
        """
        try:
            # Find all published shares grouped by analysis_id
            published_shares = self.session.query(FunnelyticsSharedAnalysis).filter(
                FunnelyticsSharedAnalysis.expires_at.is_(None)
            ).order_by(
                FunnelyticsSharedAnalysis.analysis_id,
                FunnelyticsSharedAnalysis.created_at  # Oldest first
            ).all()

            # Group by analysis_id
            analysis_groups = defaultdict(list)
            for share in published_shares:
                analysis_groups[share.analysis_id].append(share)

            # Delete duplicates (keep the oldest for each analysis_id)
            deleted_count = 0
            for analysis_id, shares in analysis_groups.items():
                if len(shares) > 1:
                    # Keep the first (oldest), delete the rest
                    for duplicate_share in shares[1:]:
                        self.session.delete(duplicate_share)
                        deleted_count += 1

            if deleted_count > 0:
                self.session.commit()

            return deleted_count
        except Exception:
            self.session.rollback()
            return 0
