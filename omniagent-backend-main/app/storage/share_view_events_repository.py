"""
Repository for managing share view events.
Handles recording and querying individual view events for all share types.
"""

import logging
from datetime import datetime
from uuid import UUID

from sqlalchemy import desc, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.storage.models import ShareViewEvent

logger = logging.getLogger(__name__)


class ShareViewEventsRepository:
    """Repository for share view event operations."""

    def __init__(self, session: Session):
        self.session = session

    def record_view_event(
        self,
        share_token: str | UUID,
        share_type: str,
        viewer_user_id: str,
        tile_id: str | None = None
    ) -> ShareViewEvent | None:
        """
        Record a new view event.

        Args:
            share_token: UUID of the shared resource
            share_type: Type of share ('conversation', 'funnelytics', 'file')
            viewer_user_id: User ID of the viewer
            tile_id: The tile/app that generated this share

        Returns:
            ShareViewEvent if created, None if duplicate
        """
        try:
            # Convert string to UUID if needed
            if isinstance(share_token, str):
                try:
                    share_token = UUID(share_token)
                except ValueError as ve:
                    logger.error(f"Invalid share_token UUID format: {share_token} - {ve}")
                    return None

            # Validate share_type
            if share_type not in ["conversation", "funnelytics", "file", "qualisight"]:
                logger.error(f"Invalid share_type: {share_type}")
                return None

            view_event = ShareViewEvent(
                share_token=share_token,
                share_type=share_type,
                tile_id=tile_id,
                viewer_user_id=viewer_user_id,
                viewed_at=datetime.utcnow()
            )

            self.session.add(view_event)
            self.session.commit()
            self.session.refresh(view_event)

            return view_event

        except IntegrityError as e:
            # This is expected when there's a duplicate view
            self.session.rollback()
            logger.debug(
                f"Duplicate view event (expected): {share_type} share {share_token} "
                f"by {viewer_user_id} - {e}"
            )
            return None
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"❌ SQLAlchemyError while recording view event: {e}", exc_info=True)
            return None
        except Exception as e:
            self.session.rollback()
            logger.error(f"❌ Unexpected error while recording view event: {e}", exc_info=True)
            return None

    def get_viewers_for_share(
        self,
        share_token: str | UUID,
        limit: int | None = None
    ) -> list[dict]:
        """
        Get list of unique viewers for a specific share.

        Returns list of dicts with viewer information including:
        - viewer_user_id
        - first_viewed_at: First time they viewed it
        - last_viewed_at: Most recent view
        - view_count: Total number of views by this viewer

        Args:
            share_token: UUID of the shared resource
            limit: Optional limit on number of viewers to return

        Returns:
            List of viewer information dicts, ordered by most recent view
        """
        try:
            if isinstance(share_token, str):
                share_token = UUID(share_token)

            # Aggregate views by viewer
            query = (
                self.session.query(
                    ShareViewEvent.viewer_user_id,
                    func.min(ShareViewEvent.viewed_at).label("first_viewed_at"),
                    func.max(ShareViewEvent.viewed_at).label("last_viewed_at"),
                    func.count(ShareViewEvent.id).label("view_count")
                )
                .filter(ShareViewEvent.share_token == share_token)
                .group_by(ShareViewEvent.viewer_user_id)
                .order_by(desc("last_viewed_at"))
            )

            if limit:
                query = query.limit(limit)

            results = query.all()

            return [
                {
                    "viewer_user_id": row.viewer_user_id,
                    "first_viewed_at": row.first_viewed_at,
                    "last_viewed_at": row.last_viewed_at,
                    "view_count": row.view_count
                }
                for row in results
            ]

        except (ValueError, SQLAlchemyError) as e:
            logger.error(f"Error getting viewers for share {share_token}: {e}")
            return []

    def get_recent_viewers(
        self,
        share_token: str | UUID,
        limit: int = 5
    ) -> list[str]:
        """
        Get list of most recent viewer user IDs.

        Used for displaying "Viewed by X, Y, Z and N others" summaries.

        Args:
            share_token: UUID of the shared resource
            limit: Number of recent viewers to return (default 5)

        Returns:
            List of viewer user IDs, ordered by most recent view
        """
        try:
            if isinstance(share_token, str):
                share_token = UUID(share_token)

            # Get most recent viewers (deduplicated by user)
            subquery = (
                self.session.query(
                    ShareViewEvent.viewer_user_id,
                    func.max(ShareViewEvent.viewed_at).label("last_viewed")
                )
                .filter(ShareViewEvent.share_token == share_token)
                .group_by(ShareViewEvent.viewer_user_id)
                .subquery()
            )

            results = (
                self.session.query(subquery.c.viewer_user_id)
                .order_by(desc(subquery.c.last_viewed))
                .limit(limit)
                .all()
            )

            return [row[0] for row in results]

        except (ValueError, SQLAlchemyError) as e:
            logger.error(f"Error getting recent viewers for share {share_token}: {e}")
            return []

    def get_unique_viewer_count(self, share_token: str | UUID) -> int:
        """
        Get the total number of unique viewers for a share.

        Args:
            share_token: UUID of the shared resource

        Returns:
            Number of unique viewers
        """
        try:
            if isinstance(share_token, str):
                share_token = UUID(share_token)

            count = (
                self.session.query(ShareViewEvent.viewer_user_id)
                .filter(ShareViewEvent.share_token == share_token)
                .distinct()
                .count()
            )

            return count

        except (ValueError, SQLAlchemyError) as e:
            logger.error(f"Error counting unique viewers for share {share_token}: {e}")
            return 0

    def get_total_view_count(self, share_token: str | UUID) -> int:
        """
        Get the total number of view events for a share.

        Args:
            share_token: UUID of the shared resource

        Returns:
            Total number of view events
        """
        try:
            if isinstance(share_token, str):
                share_token = UUID(share_token)

            count = (
                self.session.query(ShareViewEvent)
                .filter(ShareViewEvent.share_token == share_token)
                .count()
            )

            return count

        except (ValueError, SQLAlchemyError) as e:
            logger.error(f"Error counting views for share {share_token}: {e}")
            return 0
