import logging
from datetime import datetime, timezone

from sqlalchemy import and_, delete
from sqlalchemy.orm import Session

from app.storage.models import QualiSightPreview, QualiSightPreviewMessage

logger = logging.getLogger(__name__)


class QualiSightPreviewRepository:
    """Repository for preview persistence used by QualiSight workflow."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_preview(
        self,
        preview_id: str,
        user_id: str,
        filters: dict,
        feedback_sources: list[str],
        messages: list[dict],
        expires_at: datetime,
        total_messages_found: int,
        sampled_messages_count: int,
        is_sampled: bool,
    ) -> QualiSightPreview:
        preview = QualiSightPreview(
            preview_id=preview_id,
            user_id=user_id,
            filters=filters,
            feedback_sources=feedback_sources,
            total_messages_found=total_messages_found,
            sampled_messages_count=sampled_messages_count,
            is_sampled=is_sampled,
            is_translated=False,
            created_at=datetime.utcnow(),  # noqa: DTZ003
            expires_at=expires_at,
            updated_at=datetime.utcnow(),  # noqa: DTZ003
        )
        try:
            self.session.add(preview)
            self.session.flush()

            for msg in messages:
                self.session.add(
                    QualiSightPreviewMessage(
                        preview_id=preview_id,
                        message_index=msg["message_index"],
                        original_message=msg["original_message"],
                        translated_message=msg.get("translated_message"),
                        booking_code=msg.get("booking_code"),
                        feedback_source=msg.get("feedback_source", "UNKNOWN"),
                        created_at_original=msg.get("created_at"),
                        merchant_id=msg.get("merchant_id"),
                        sessionid=msg.get("sessionid"),
                        created_at=datetime.utcnow(),  # noqa: DTZ003
                    )
                )

            self.session.commit()
            self.session.refresh(preview)
            return preview  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def get_preview(self, preview_id: str, user_id: str) -> tuple[QualiSightPreview | None, list[QualiSightPreviewMessage]]:
        try:
            preview = (
                self.session.query(QualiSightPreview)
                .filter(QualiSightPreview.preview_id == preview_id)
                .filter(QualiSightPreview.user_id == user_id)
                .first()
            )
            if not preview:
                return None, []

            expires_at = preview.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires_at:
                return None, []

            messages = (
                self.session.query(QualiSightPreviewMessage)
                .filter(QualiSightPreviewMessage.preview_id == preview_id)
                .order_by(QualiSightPreviewMessage.message_index.asc())
                .all()
            )
            return preview, messages
        except Exception:
            self.session.rollback()
            raise

    def set_preview_translated(self, preview_id: str, user_id: str) -> bool:
        try:
            preview = (
                self.session.query(QualiSightPreview)
                .filter(QualiSightPreview.preview_id == preview_id)
                .filter(QualiSightPreview.user_id == user_id)
                .first()
            )
            if not preview:
                return False
            preview.is_translated = True
            preview.updated_at = datetime.utcnow()  # noqa: DTZ003
            self.session.commit()
            return True
        except Exception:
            self.session.rollback()
            raise

    def update_message_translation(
        self,
        preview_id: str,
        user_id: str,
        message_index: int,
        translated_message: str,
    ) -> bool:
        try:
            preview = (
                self.session.query(QualiSightPreview)
                .filter(QualiSightPreview.preview_id == preview_id)
                .filter(QualiSightPreview.user_id == user_id)
                .first()
            )
            if not preview:
                return False

            msg = (
                self.session.query(QualiSightPreviewMessage)
                .filter(
                    and_(
                        QualiSightPreviewMessage.preview_id == preview_id,
                        QualiSightPreviewMessage.message_index == message_index,
                    )
                )
                .first()
            )
            if not msg:
                return False
            msg.translated_message = translated_message
            preview.updated_at = datetime.utcnow()  # noqa: DTZ003
            self.session.commit()
            return True
        except Exception:
            self.session.rollback()
            raise

    def update_message_translations_batch(
        self,
        preview_id: str,
        user_id: str,
        translated_by_index: dict[int, str],
    ) -> int:
        try:
            if not translated_by_index:
                return 0

            preview = (
                self.session.query(QualiSightPreview)
                .filter(QualiSightPreview.preview_id == preview_id)
                .filter(QualiSightPreview.user_id == user_id)
                .first()
            )
            if not preview:
                return 0

            target_indexes = list(translated_by_index.keys())
            messages = (
                self.session.query(QualiSightPreviewMessage)
                .filter(QualiSightPreviewMessage.preview_id == preview_id)
                .filter(QualiSightPreviewMessage.message_index.in_(target_indexes))
                .all()
            )

            updated_count = 0
            for message in messages:
                translated = translated_by_index.get(message.message_index)
                if translated is None:
                    continue
                message.translated_message = translated
                updated_count += 1

            if updated_count > 0:
                preview.updated_at = datetime.utcnow()  # noqa: DTZ003
                self.session.commit()

            return updated_count
        except Exception:
            self.session.rollback()
            raise

    def delete_preview(self, preview_id: str, user_id: str) -> bool:
        try:
            preview = (
                self.session.query(QualiSightPreview)
                .filter(QualiSightPreview.preview_id == preview_id)
                .filter(QualiSightPreview.user_id == user_id)
                .first()
            )
            if not preview:
                return False
            self.session.execute(
                delete(QualiSightPreviewMessage).where(
                    QualiSightPreviewMessage.preview_id == preview_id
                )
            )
            self.session.delete(preview)
            self.session.commit()
            return True
        except Exception:
            self.session.rollback()
            raise
