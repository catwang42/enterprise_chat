import logging
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import and_, desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.storage.models import FunnelyticsFeatureRequest, FunnelyticsFeatureVote

logger = logging.getLogger(__name__)


class FunnelyticsFeatureRequestRepository:
    """Repository for managing Funnelytics feature requests and votes."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_requests(
        self,
        sort_by: str = "votes",
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[FunnelyticsFeatureRequest], int]:
        """
        List feature requests sorted by votes or recency.
        Returns (requests, total_count).
        """
        query = self.session.query(FunnelyticsFeatureRequest)
        total_count = query.count()

        if sort_by == "votes":
            query = query.order_by(
                desc(FunnelyticsFeatureRequest.vote_count),
                desc(FunnelyticsFeatureRequest.created_at),
            )
        else:
            query = query.order_by(desc(FunnelyticsFeatureRequest.created_at))

        requests = query.offset((page - 1) * page_size).limit(page_size).all()
        return requests, total_count

    def get_request(self, request_id: int) -> Optional[FunnelyticsFeatureRequest]:
        """Get a feature request by ID."""
        return (
            self.session.query(FunnelyticsFeatureRequest)
            .filter(FunnelyticsFeatureRequest.id == request_id)
            .first()
        )

    def create_request(
        self, title: str, description: Optional[str], requested_by: str
    ) -> FunnelyticsFeatureRequest:
        """Create a new feature request."""
        feature_request = FunnelyticsFeatureRequest(
            title=title,
            description=description,
            requested_by=requested_by,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        try:
            self.session.add(feature_request)
            self.session.commit()
            self.session.refresh(feature_request)
            return feature_request
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to create feature request: {e!s}") from e

    def toggle_vote(self, feature_request_id: int, user_id: str) -> Tuple[bool, int]:
        """
        Toggle a vote on a feature request.
        Returns (voted: bool, new_vote_count: int).
        """
        feature_request = self.get_request(feature_request_id)
        if not feature_request:
            raise ValueError(f"Feature request {feature_request_id} not found")

        existing_vote = (
            self.session.query(FunnelyticsFeatureVote)
            .filter(
                and_(
                    FunnelyticsFeatureVote.feature_request_id == feature_request_id,
                    FunnelyticsFeatureVote.user_id == user_id,
                )
            )
            .first()
        )

        try:
            if existing_vote:
                self.session.delete(existing_vote)
                feature_request.vote_count = max((feature_request.vote_count or 0) - 1, 0)
                voted = False
            else:
                vote = FunnelyticsFeatureVote(
                    feature_request_id=feature_request_id,
                    user_id=user_id,
                    created_at=datetime.utcnow(),
                )
                self.session.add(vote)
                feature_request.vote_count = (feature_request.vote_count or 0) + 1
                voted = True

            feature_request.updated_at = datetime.utcnow()
            self.session.commit()
            return voted, feature_request.vote_count
        except IntegrityError:
            self.session.rollback()
            raise ValueError("Vote operation failed due to a conflict")
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to toggle vote: {e!s}") from e

    def update_status(self, feature_request_id: int, status: str) -> FunnelyticsFeatureRequest:
        """Update the status of a feature request."""
        valid_statuses = {"open", "planned", "in_progress", "completed", "declined"}
        if status not in valid_statuses:
            raise ValueError(f"Invalid status: {status}. Must be one of {valid_statuses}")

        feature_request = self.get_request(feature_request_id)
        if not feature_request:
            raise ValueError(f"Feature request {feature_request_id} not found")

        try:
            feature_request.status = status
            feature_request.updated_at = datetime.utcnow()
            self.session.commit()
            self.session.refresh(feature_request)
            return feature_request
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to update status: {e!s}") from e

    def delete_request(self, feature_request_id: int, user_id: str) -> bool:
        """Delete a feature request. Only the author can delete."""
        feature_request = self.get_request(feature_request_id)
        if not feature_request:
            return False
        if feature_request.requested_by != user_id:
            raise PermissionError("Only the request author can delete it")

        try:
            self.session.delete(feature_request)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to delete feature request: {e!s}") from e

    def has_voted(self, feature_request_id: int, user_id: str) -> bool:
        """Check if a user has voted for a feature request."""
        return (
            self.session.query(FunnelyticsFeatureVote)
            .filter(
                and_(
                    FunnelyticsFeatureVote.feature_request_id == feature_request_id,
                    FunnelyticsFeatureVote.user_id == user_id,
                )
            )
            .first()
            is not None
        )

    def get_user_votes(self, user_id: str) -> List[int]:
        """Get all feature request IDs that a user has voted for."""
        votes = (
            self.session.query(FunnelyticsFeatureVote.feature_request_id)
            .filter(FunnelyticsFeatureVote.user_id == user_id)
            .all()
        )
        return [v[0] for v in votes]
