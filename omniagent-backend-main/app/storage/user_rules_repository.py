import logging
from datetime import datetime
from typing import List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.storage.models import UserRules

logger = logging.getLogger(__name__)


class UserRulesRepository:
    """Repository class for managing user rules in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_user_rules(self, username: str) -> Optional[UserRules]:
        """Get user rules by username."""
        try:
            return (
                self.session.query(UserRules)
                .filter(UserRules.username == username)
                .first()
            )
        except Exception:
            self.session.rollback()
            raise

    def create_user_rules(self, username: str, rules_content: str) -> UserRules:
        """Create new user rules."""
        user_rules = UserRules(
            username=username,
            rules_content=rules_content,
            favorites=[],  # Initialize with empty favorites
            created_at=datetime.utcnow(),  # noqa: DTZ003
            updated_at=datetime.utcnow(),  # noqa: DTZ003
        )

        try:
            self.session.add(user_rules)
            self.session.commit()
            return user_rules  # noqa: TRY300
        except IntegrityError as e:
            self.session.rollback()
            msg = f"User rules already exist for username: {username}"
            raise ValueError(msg) from e
        except Exception:
            self.session.rollback()
            raise

    def update_user_rules(
        self, username: str, rules_content: str
    ) -> Optional[UserRules]:
        """Update existing user rules."""
        try:
            user_rules = self.get_user_rules(username)
            if not user_rules:
                return None

            user_rules.rules_content = rules_content
            user_rules.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return user_rules  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def upsert_user_rules(self, username: str, rules_content: str) -> UserRules:
        """Create or update user rules."""
        try:
            existing_rules = self.get_user_rules(username)

            if existing_rules:
                existing_rules.rules_content = rules_content
                existing_rules.updated_at = datetime.utcnow()  # noqa: DTZ003
                self.session.commit()
                return existing_rules
            return self.create_user_rules(username, rules_content)
        except Exception:
            self.session.rollback()
            raise

    def delete_user_rules(self, username: str) -> bool:
        """Delete user rules by username."""
        try:
            user_rules = self.get_user_rules(username)
            if not user_rules:
                return False

            self.session.delete(user_rules)
            self.session.commit()
            return True  # noqa: TRY300
        except Exception:
            self.session.rollback()
            raise

    def list_all_user_rules(self) -> list[UserRules]:
        """Get all user rules."""
        try:
            return self.session.query(UserRules).all()
        except Exception:
            self.session.rollback()
            raise

    # Favorites-specific methods
    def get_user_favorites(self, username: str) -> List[str]:
        """Get user's favorite app IDs."""
        try:
            user_rules = self.get_user_rules(username)
            if user_rules:
                # Handle case where favorites column exists but is None
                return user_rules.favorites or []
            return []
        except Exception:
            self.session.rollback()
            raise

    def add_favorite(self, username: str, app_id: str) -> List[str]:
        """Add an app to user's favorites. Creates user record if needed."""
        try:
            user_rules = self.get_user_rules(username)
            
            if not user_rules:
                # Create new user record with this favorite
                user_rules = UserRules(
                    username=username,
                    rules_content=None,
                    favorites=[app_id],
                    created_at=datetime.utcnow(),  # noqa: DTZ003
                    updated_at=datetime.utcnow(),  # noqa: DTZ003
                )
                self.session.add(user_rules)
            else:
                # Update existing record
                current_favorites = user_rules.favorites or []
                if app_id not in current_favorites:
                    user_rules.favorites = current_favorites + [app_id]
                    user_rules.updated_at = datetime.utcnow()  # noqa: DTZ003
            
            self.session.commit()
            return user_rules.favorites or []
        except Exception:
            self.session.rollback()
            raise

    def remove_favorite(self, username: str, app_id: str) -> List[str]:
        """Remove an app from user's favorites."""
        try:
            user_rules = self.get_user_rules(username)
            if not user_rules or not user_rules.favorites:
                return []
            
            current_favorites = user_rules.favorites
            if app_id in current_favorites:
                user_rules.favorites = [fav for fav in current_favorites if fav != app_id]
                user_rules.updated_at = datetime.utcnow()  # noqa: DTZ003
                self.session.commit()
            
            return user_rules.favorites or []
        except Exception:
            self.session.rollback()
            raise

    def toggle_favorite(self, username: str, app_id: str) -> tuple[List[str], bool]:
        """Toggle favorite status. Returns (updated_favorites, is_now_favorite)."""
        try:
            current_favorites = self.get_user_favorites(username)
            
            if app_id in current_favorites:
                updated_favorites = self.remove_favorite(username, app_id)
                return (updated_favorites, False)
            else:
                updated_favorites = self.add_favorite(username, app_id)
                return (updated_favorites, True)
        except Exception:
            self.session.rollback()
            raise

    def is_favorited(self, username: str, app_id: str) -> bool:
        """Check if an app is favorited by the user."""
        try:
            favorites = self.get_user_favorites(username)
            return app_id in favorites
        except Exception:
            self.session.rollback()
            raise
