"""
Google OAuth Tokens Repository
Handles storage and retrieval of Google OAuth tokens
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from app.storage.connection import get_session

logger = logging.getLogger(__name__)


@dataclass
class GoogleToken:
    """Data class for Google OAuth token"""
    user_id: str
    access_token: str
    refresh_token: Optional[str]
    expires_at: Optional[datetime]
    scopes: List[str]
    token_type: str
    created_at: Optional[datetime]
    updated_at: Optional[datetime]


class GoogleTokensRepository:
    """Repository for managing Google OAuth tokens"""

    def store_tokens(self, user_id: str, token_data: Dict[str, Any]) -> bool:
        """Store or update Google OAuth tokens for a user"""
        try:
            # Parse token data
            access_token = token_data.get("access_token")
            refresh_token = token_data.get("refresh_token")
            expires_at = token_data.get("expires_at")
            scopes = token_data.get("scopes", [])
            token_type = token_data.get("token_type", "Bearer")

            # Convert expires_at to datetime if it's a timestamp
            if expires_at and isinstance(expires_at, (int, float)):
                expires_at = datetime.fromtimestamp(expires_at)

            # Convert scopes list to PostgreSQL array format
            scopes_array = "{" + ",".join(f'"{scope}"' for scope in scopes) + "}"

            session_gen = get_session()
            session = next(session_gen)
            try:
                # Use UPSERT (ON CONFLICT DO UPDATE) to handle both insert and update
                query = text("""
                    INSERT INTO google_tokens (user_id, access_token, refresh_token, expires_at, scopes, token_type)
                    VALUES (:user_id, :access_token, :refresh_token, :expires_at, :scopes, :token_type)
                    ON CONFLICT (user_id) DO UPDATE SET
                        access_token = EXCLUDED.access_token,
                        refresh_token = EXCLUDED.refresh_token,
                        expires_at = EXCLUDED.expires_at,
                        scopes = EXCLUDED.scopes,
                        token_type = EXCLUDED.token_type,
                        updated_at = NOW()
                """)

                session.execute(query, {
                    "user_id": user_id,
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "expires_at": expires_at,
                    "scopes": scopes_array,
                    "token_type": token_type
                })
                session.commit()

                logger.info(f"Successfully stored Google tokens for user: {user_id}")
                return True

            except Exception as e:
                session.rollback()
                logger.error(f"Database error storing Google tokens for user {user_id}: {e}")
                return False
            finally:
                # Properly trigger the cleanup logic from get_session()
                try:
                    next(session_gen)
                except StopIteration:
                    pass  # Expected when generator completes

        except Exception as e:
            logger.error(f"Error storing Google tokens for user {user_id}: {e}")
            return False

    def get_tokens(self, user_id: str) -> Optional[GoogleToken]:
        """Retrieve Google OAuth tokens for a user"""
        try:
            session_gen = get_session()
            session = next(session_gen)
            try:
                query = text("""
                    SELECT user_id, access_token, refresh_token, expires_at, scopes, token_type, created_at, updated_at
                    FROM google_tokens
                    WHERE user_id = :user_id
                """)

                result = session.execute(query, {"user_id": user_id}).fetchone()

                if result:
                    return GoogleToken(
                        user_id=result.user_id,
                        access_token=result.access_token,
                        refresh_token=result.refresh_token,
                        expires_at=result.expires_at,
                        scopes=result.scopes or [],  # PostgreSQL array
                        token_type=result.token_type,
                        created_at=result.created_at,
                        updated_at=result.updated_at
                    )

                return None

            finally:
                # Properly trigger the cleanup logic from get_session()
                try:
                    next(session_gen)
                except StopIteration:
                    pass  # Expected when generator completes

        except Exception as e:
            logger.error(f"Error retrieving Google tokens for user {user_id}: {e}")
            return None

    def delete_tokens(self, user_id: str) -> bool:
        """Delete Google OAuth tokens for a user"""
        try:
            session_gen = get_session()
            session = next(session_gen)
            try:
                query = text("DELETE FROM google_tokens WHERE user_id = :user_id")
                result = session.execute(query, {"user_id": user_id})
                session.commit()

                deleted_count = result.rowcount
                if deleted_count > 0:
                    logger.info(f"Successfully deleted Google tokens for user: {user_id}")
                    return True
                logger.warning(f"No Google tokens found to delete for user: {user_id}")
                return False

            except Exception as e:
                session.rollback()
                logger.error(f"Database error deleting Google tokens for user {user_id}: {e}")
                return False
            finally:
                # Properly trigger the cleanup logic from get_session()
                try:
                    next(session_gen)
                except StopIteration:
                    pass  # Expected when generator completes

        except Exception as e:
            logger.error(f"Error deleting Google tokens for user {user_id}: {e}")
            return False


# Global repository instance
google_tokens_repository = GoogleTokensRepository()
