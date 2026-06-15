"""
Authentication Service

Handles all authentication-related operations including JWT parsing,
session management, and user information extraction.
"""

import logging

from fastapi import Request

from app.utils.jwt_utils import get_username_from_request as jwt_get_username

logger = logging.getLogger(__name__)


class AuthService:
    """Service for handling authentication operations."""

    @staticmethod
    def get_username_from_request(request: Request) -> str:
        """Extract username from request cookies or headers using the JWT utility."""
        username = jwt_get_username(request)
        logger.info(f"Auth Service: Username from JWT utils: '{username}'")
        return username

    @staticmethod
    async def extract_groups_from_request(request: Request) -> list[str]:
        """
        Extract groups/roles from session-based authentication.

        Returns:
            List of user groups/roles
        """
        # Try to get session ID from cookies
        session_id = request.cookies.get("auth-session")
        logger.info(f"Auth Service: Session ID from cookies: {session_id}")
        logger.info(f"Auth Service: All cookies: {dict(request.cookies)}")

        if not session_id:
            # Fallback for development/testing
            groups_header = request.headers.get("X-Groups", "")
            logger.info(f"Auth Service: No session ID, using X-Groups header: '{groups_header}'")
            return groups_header.split(",") if groups_header else []

        try:
            # Use improved JWT validation from jwt_utils
            from app.utils.jwt_utils import get_jwt_token_from_session

            # Get JWT token with retry logic
            id_token = get_jwt_token_from_session(session_id)
            logger.info(f"Auth Service: JWT token from session {session_id}: {'Found' if id_token else 'Not found'}")

            if not id_token:
                logger.warning(f"No JWT token found in session {session_id}")
                return []

            # Import here to avoid circular imports
            from app.routes.oidc import oidc_auth_manager

            # Verify and decode the JWT token with JWK rotation fallback
            from app.utils.jwt_utils import verify_token_with_jwk_fallback
            decoded_claims = await verify_token_with_jwk_fallback(id_token)
            logger.info(f"Auth Service: Decoded JWT claims keys: {list(decoded_claims.keys())}")

            # Extract groups/roles from verified JWT
            groups = []
            # Use same fields as other services for consistency
            from app.agents.config.permissions import DEFAULT_JWT_GROUPS_FIELDS

            for groups_field in DEFAULT_JWT_GROUPS_FIELDS:
                groups_data = decoded_claims.get(groups_field, [])
                if groups_data:
                    if isinstance(groups_data, list):
                        groups.extend(groups_data)
                    elif isinstance(groups_data, str):
                        groups.append(groups_data)
                    msg = f"Auth Service: Extracted groups {groups} from JWT field '{groups_field}'"
                    # logger.info(msg)
                    break

            return groups

        except Exception as e:
            logger.error(f"Error extracting groups from session: {e}", exc_info=True)
            return []

    @staticmethod
    async def extract_user_info_from_request(request: Request) -> tuple[str, list[str]]:
        """Extract username and groups/roles from request. Returns (username, groups)"""
        username = AuthService.get_username_from_request(request)
        groups = await AuthService.extract_groups_from_request(request)
        return (username, groups)
