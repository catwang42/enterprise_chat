"""
Repository for managing user file shares.
Handles CRUD operations for shared CSV and Markdown files.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.storage.models import UserFileShare
from app.storage.share_viewer_mixin import ShareViewerMixin

logger = logging.getLogger(__name__)


class UserFileShareRepository(ShareViewerMixin):
    """Repository for user file share operations."""

    def __init__(self, session: Session):
        self.session = session

    def _get_share_type(self) -> str:
        """Return the share type for file shares."""
        return 'file'

    def create_file_share(
        self,
        s3_key: str,
        filename: str,
        content_type: str,
        shared_by_user_id: str,
        file_size: Optional[int] = None,
        expires_in_hours: int = 168,  # 7 days default
        file_category: str = "export",
        source_context: Optional[dict] = None
    ) -> UserFileShare:
        """Create a new file share with a unique share token."""
        try:
            # Calculate expiration time
            expires_at = datetime.utcnow() + timedelta(hours=expires_in_hours) if expires_in_hours > 0 else None

            file_share = UserFileShare(
                s3_key=s3_key,
                filename=filename,
                content_type=content_type,
                file_size=file_size,
                shared_by_user_id=shared_by_user_id,
                expires_at=expires_at if expires_at else datetime.utcnow() + timedelta(hours=168),  # Default 7 days
                file_category=file_category or "export",  # Default to export
                source_context=source_context
            )

            self.session.add(file_share)
            self.session.commit()
            self.session.refresh(file_share)

            logger.info(f"Created file share: {filename} for user {shared_by_user_id}")
            return file_share

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"Failed to create file share: {e}")
            raise ValueError(f"Failed to create file share: {e!s}") from e

    def get_file_share_by_token(self, share_token: str) -> Optional[UserFileShare]:
        """Get a file share by its share token."""
        return self.session.query(UserFileShare).filter(
            UserFileShare.share_token == share_token
        ).first()

    def get_public_file_share(self, share_token: str) -> Optional[UserFileShare]:
        """Get a public file share by token if it's not expired and allows public access."""
        file_share = self.get_file_share_by_token(share_token)

        if not file_share:
            return None

        if not file_share.allow_public_access:
            logger.warning(f"File share {share_token} does not allow public access")
            return None

        if file_share.is_expired():
            logger.warning(f"File share {share_token} has expired")
            return None

        return file_share

    def increment_access_count(self, share_token: str) -> bool:
        """Increment the access count for a file share."""
        try:
            file_share = self.get_file_share_by_token(share_token)
            if file_share:
                file_share.increment_access_count()
                self.session.commit()
                return True
            return False
        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"Failed to increment access count: {e}")
            return False

    def get_user_file_shares(self, user_id: str, limit: int = 50) -> List[UserFileShare]:
        """Get all file shares for a user."""
        return self.session.query(UserFileShare).filter(
            UserFileShare.shared_by_user_id == user_id
        ).order_by(UserFileShare.created_at.desc()).limit(limit).all()

    def revoke_file_share(self, share_token: str, user_id: str) -> bool:
        """Revoke a file share (delete it) if the user owns it."""
        try:
            file_share = self.session.query(UserFileShare).filter(
                UserFileShare.share_token == share_token,
                UserFileShare.shared_by_user_id == user_id
            ).first()

            if file_share:
                self.session.delete(file_share)
                self.session.commit()
                logger.info(f"Revoked file share {share_token} for user {user_id}")
                return True

            logger.warning(f"File share {share_token} not found or not owned by user {user_id}")
            return False

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"Failed to revoke file share: {e}")
            return False

    def cleanup_expired_shares(self) -> int:
        """Remove expired file shares. Returns count of deleted shares."""
        try:
            expired_shares = self.session.query(UserFileShare).filter(
                UserFileShare.expires_at < datetime.utcnow()
            ).all()

            count = len(expired_shares)

            for share in expired_shares:
                self.session.delete(share)

            self.session.commit()

            if count > 0:
                logger.info(f"Cleaned up {count} expired file shares")

            return count

        except SQLAlchemyError as e:
            self.session.rollback()
            logger.error(f"Failed to cleanup expired shares: {e}")
            return 0

    def get_share_statistics(self, user_id: str) -> dict:
        """Get statistics about user's file shares."""
        try:
            total_shares = self.session.query(UserFileShare).filter(
                UserFileShare.shared_by_user_id == user_id
            ).count()

            active_shares = self.session.query(UserFileShare).filter(
                UserFileShare.shared_by_user_id == user_id,
                UserFileShare.expires_at > datetime.utcnow()
            ).count()

            total_access_count = self.session.query(UserFileShare.access_count).filter(
                UserFileShare.shared_by_user_id == user_id
            ).all()

            total_accesses = sum(count[0] for count in total_access_count if count[0])

            return {
                "total_shares": total_shares,
                "active_shares": active_shares,
                "expired_shares": total_shares - active_shares,
                "total_accesses": total_accesses
            }

        except SQLAlchemyError as e:
            logger.error(f"Failed to get share statistics: {e}")
            return {
                "total_shares": 0,
                "active_shares": 0,
                "expired_shares": 0,
                "total_accesses": 0
            }
