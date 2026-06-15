from datetime import datetime, timezone, timedelta
from typing import List, Optional

from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.storage.models import MessageBanner

# Singapore timezone offset (UTC+8)
SGT_OFFSET = timedelta(hours=8)

def get_sgt_now() -> datetime:
    """Get current time in SGT (Singapore Time) as a naive datetime."""
    utc_now = datetime.now(timezone.utc)
    sgt_now = utc_now + SGT_OFFSET
    # Return as naive datetime (no timezone info) to match database storage
    return sgt_now.replace(tzinfo=None)


class MessageBannerRepository:
    """Repository class for managing message banners in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_banner_by_id(self, banner_id: int) -> Optional[MessageBanner]:
        """Get banner by ID."""
        try:
            return (
                self.session.query(MessageBanner)
                .filter(MessageBanner.id == banner_id)
                .first()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_active_banners(self) -> List[MessageBanner]:
        """
        Get all currently effective banners.
        Filters by is_active, effective_date, and expiry_date.
        Returns banners ordered by priority (descending) then created_at (ascending).
        """
        try:
            now = get_sgt_now()
            return (
                self.session.query(MessageBanner)
                .filter(
                    and_(
                        MessageBanner.is_active == True,
                        MessageBanner.effective_date <= now,
                        MessageBanner.expiry_date > now
                    )
                )
                .order_by(MessageBanner.priority.desc(), MessageBanner.created_at.asc())
                .all()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_all_banners(self) -> List[MessageBanner]:
        """Get all banners (admin view). Ordered by created_at descending."""
        try:
            return (
                self.session.query(MessageBanner)
                .order_by(MessageBanner.created_at.desc())
                .all()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def create_banner(
        self,
        title: str,
        message: str,
        banner_type: str,
        effective_date: datetime,
        created_by: str,
        expiry_date: Optional[datetime] = None,
        priority: int = 0,
        is_active: bool = True,
    ) -> MessageBanner:
        """Create new message banner."""
        banner = MessageBanner(
            title=title,
            message=message,
            banner_type=banner_type,
            is_active=is_active,
            priority=priority,
            effective_date=effective_date,
            expiry_date=expiry_date if expiry_date is not None else get_sgt_now(),
            created_by=created_by,
            modified_by=created_by,
            created_at=get_sgt_now(),
            updated_at=get_sgt_now(),
        )

        try:
            self.session.add(banner)
            self.session.commit()
            self.session.refresh(banner)
            return banner
        except IntegrityError as e:
            self.session.rollback()
            msg = f"Failed to create message banner: {e}"
            raise ValueError(msg) from e
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update_banner(
        self,
        banner_id: int,
        modified_by: str,
        title: Optional[str] = None,
        message: Optional[str] = None,
        banner_type: Optional[str] = None,
        effective_date: Optional[datetime] = None,
        expiry_date: Optional[datetime] = None,
        priority: Optional[int] = None,
        is_active: Optional[bool] = None,
    ) -> Optional[MessageBanner]:
        """Update existing message banner. Only updates provided fields."""
        try:
            banner = self.get_banner_by_id(banner_id)
            if not banner:
                return None

            # Update only provided fields
            if title is not None:
                banner.title = title
            if message is not None:
                banner.message = message
            if banner_type is not None:
                banner.banner_type = banner_type
            if effective_date is not None:
                banner.effective_date = effective_date
            if expiry_date is not None:
                banner.expiry_date = expiry_date
            if priority is not None:
                banner.priority = priority
            if is_active is not None:
                banner.is_active = is_active

            banner.modified_by = modified_by
            banner.updated_at = get_sgt_now()

            self.session.commit()
            self.session.refresh(banner)
            return banner
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def delete_banner(self, banner_id: int, soft_delete: bool = True) -> bool:
        """
        Delete message banner.
        
        Args:
            banner_id: ID of banner to delete
            soft_delete: If True, sets is_active=False. If False, hard deletes.
        
        Returns:
            True if banner was deleted, False if not found
        """
        try:
            banner = self.get_banner_by_id(banner_id)
            if not banner:
                return False

            if soft_delete:
                banner.is_active = False
                banner.updated_at = get_sgt_now()
                self.session.commit()
            else:
                self.session.delete(banner)
                self.session.commit()
            
            return True
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_banners_by_creator(self, username: str) -> List[MessageBanner]:
        """Get all banners created by a specific user."""
        try:
            return (
                self.session.query(MessageBanner)
                .filter(MessageBanner.created_by == username)
                .order_by(MessageBanner.created_at.desc())
                .all()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

