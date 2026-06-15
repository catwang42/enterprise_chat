"""
Repository for managing conversation shares.
Handles CRUD operations for shared conversations.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.storage.models import ConversationShare
from app.storage.share_viewer_mixin import ShareViewerMixin

logger = logging.getLogger(__name__)

# Far-future date used to represent "never expire" shares
NEVER_EXPIRE_DATE = datetime(9999, 12, 31, 23, 59, 59)


class ConversationShareRepository(ShareViewerMixin):
    """Repository for conversation share operations."""

    def __init__(self, session: Session):
        self.session = session

    def _get_share_type(self) -> str:
        """Return the share type for conversation shares."""
        return 'conversation'

    def create_conversation_share(
        self,
        session_id: str,
        shared_by_user_id: str,
        conversation_title: Optional[str] = None,
        expires_in_hours: int = 168,  # 7 days default
        share_description: Optional[str] = None
    ) -> ConversationShare:
        """Create a new conversation share with a unique share token."""
        try:
            # Calculate expiration time - use far-future date for "never expire" (0)
            if expires_in_hours == 0:
                expires_at = NEVER_EXPIRE_DATE
            elif expires_in_hours > 0:
                expires_at = datetime.utcnow() + timedelta(hours=expires_in_hours)
            else:
                expires_at = datetime.utcnow() + timedelta(hours=168)  # Default 7 days for negative/missing

            conversation_share = ConversationShare(
                session_id=session_id,
                shared_by_user_id=shared_by_user_id,
                conversation_title=conversation_title,
                expires_at=expires_at,
                share_description=share_description
            )

            self.session.add(conversation_share)
            self.session.commit()
            self.session.refresh(conversation_share)

            logger.info(f"Created conversation share for session {session_id} by user {shared_by_user_id}")
            return conversation_share

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"Failed to create conversation share: {e}")
            raise ValueError(f"Failed to create conversation share: {e!s}") from e

    def get_conversation_share_by_token(self, share_token: str) -> Optional[ConversationShare]:
        """Get a conversation share by its share token."""
        try:
            # Convert string to UUID if needed
            if isinstance(share_token, str):
                share_token_uuid = UUID(share_token)
            else:
                share_token_uuid = share_token

            return (
                self.session.query(ConversationShare)
                .filter(ConversationShare.share_token == share_token_uuid)
                .first()
            )
        except (ValueError, SQLAlchemyError) as e:
            logger.error(f"Error getting conversation share by token {share_token}: {e}")
            return None

    def get_conversation_shares_by_user(
        self,
        user_id: str,
        limit: int = 50,
        include_expired: bool = False
    ) -> List[ConversationShare]:
        """Get all conversation shares created by a user."""
        try:
            query = (
                self.session.query(ConversationShare)
                .filter(ConversationShare.shared_by_user_id == user_id)
                .order_by(ConversationShare.created_at.desc())
            )

            if not include_expired:
                query = query.filter(ConversationShare.expires_at > datetime.utcnow())

            return query.limit(limit).all()

        except SQLAlchemyError as e:
            logger.error(f"Error getting conversation shares for user {user_id}: {e}")
            return []

    def get_conversation_shares_by_session(self, session_id: str) -> List[ConversationShare]:
        """Get all shares for a specific conversation session."""
        try:
            return (
                self.session.query(ConversationShare)
                .filter(ConversationShare.session_id == session_id)
                .order_by(ConversationShare.created_at.desc())
                .all()
            )
        except SQLAlchemyError as e:
            logger.error(f"Error getting shares for session {session_id}: {e}")
            return []

    def update_conversation_share(
        self,
        share_token: str,
        conversation_title: Optional[str] = None,
        share_description: Optional[str] = None,
        expires_in_hours: Optional[int] = None
    ) -> Optional[ConversationShare]:
        """Update an existing conversation share."""
        try:
            share_token_uuid = UUID(share_token)
            conversation_share = (
                self.session.query(ConversationShare)
                .filter(ConversationShare.share_token == share_token_uuid)
                .first()
            )

            if not conversation_share:
                return None

            # Update fields if provided
            if conversation_title is not None:
                conversation_share.conversation_title = conversation_title
            if share_description is not None:
                conversation_share.share_description = share_description
            if expires_in_hours is not None:
                if expires_in_hours == 0:
                    conversation_share.expires_at = NEVER_EXPIRE_DATE
                else:
                    conversation_share.expires_at = datetime.utcnow() + timedelta(hours=expires_in_hours)

            conversation_share.updated_at = datetime.utcnow()

            self.session.commit()
            self.session.refresh(conversation_share)

            logger.info(f"Updated conversation share {share_token}")
            return conversation_share

        except (ValueError, SQLAlchemyError) as e:
            self.session.rollback()
            logger.error(f"Error updating conversation share {share_token}: {e}")
            return None

    def increment_access_count(self, share_token: str) -> bool:
        try:
            share_token_uuid = UUID(share_token)
            conversation_share = (
                self.session.query(ConversationShare)
                .filter(ConversationShare.share_token == share_token_uuid)
                .first()
            )

            if not conversation_share:
                return False

            conversation_share.increment_access_count()
            self.session.commit()

            return True

        except (ValueError, SQLAlchemyError) as e:
            self.session.rollback()
            logger.error(f"Error incrementing access count for {share_token}: {e}")
            return False

    def delete_conversation_share(self, share_token: str, user_id: Optional[str] = None) -> bool:
        """Delete a conversation share. If user_id is provided, only allow deletion by owner."""
        try:
            share_token_uuid = UUID(share_token)
            query = (
                self.session.query(ConversationShare)
                .filter(ConversationShare.share_token == share_token_uuid)
            )

            # If user_id provided, ensure only owner can delete
            if user_id:
                query = query.filter(ConversationShare.shared_by_user_id == user_id)

            conversation_share = query.first()

            if not conversation_share:
                return False

            self.session.delete(conversation_share)
            self.session.commit()

            logger.info(f"Deleted conversation share {share_token}")
            return True

        except (ValueError, SQLAlchemyError) as e:
            self.session.rollback()
            logger.error(f"Error deleting conversation share {share_token}: {e}")
            return False

    def cleanup_expired_shares(self) -> int:
        """Remove all expired conversation shares. Returns number of deleted shares."""
        try:
            result = (
                self.session.query(ConversationShare)
                .filter(ConversationShare.expires_at <= datetime.utcnow())
                .delete(synchronize_session=False)
            )

            self.session.commit()
            logger.info(f"Cleaned up {result} expired conversation shares")
            return result

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"Error cleaning up expired shares: {e}")
            return 0

    def get_share_statistics(self, user_id: str) -> dict:
        """Get sharing statistics for a user."""
        try:
            total_shares = (
                self.session.query(ConversationShare)
                .filter(ConversationShare.shared_by_user_id == user_id)
                .count()
            )

            active_shares = (
                self.session.query(ConversationShare)
                .filter(
                    ConversationShare.shared_by_user_id == user_id,
                    ConversationShare.expires_at > datetime.utcnow()
                )
                .count()
            )

            total_views = (
                self.session.query(ConversationShare.access_count)
                .filter(ConversationShare.shared_by_user_id == user_id)
                .all()
            )
            total_view_count = sum(row[0] for row in total_views if row[0])

            return {
                "total_shares": total_shares,
                "active_shares": active_shares,
                "expired_shares": total_shares - active_shares,
                "total_views": total_view_count
            }

        except SQLAlchemyError as e:
            logger.error(f"Error getting share statistics for user {user_id}: {e}")
            return {
                "total_shares": 0,
                "active_shares": 0,
                "expired_shares": 0,
                "total_views": 0
            }
