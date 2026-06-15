"""
Data Agent Authentication Service

Handles OAuth token exchange for Data Agent API authentication.
"""

import logging
from typing import Optional

from app.core.config import app_config

logger = logging.getLogger(__name__)


class DataAgentAuthService:
    """Service for handling Data Agent authentication via OAuth token exchange."""

    @staticmethod
    async def get_data_agent_token(session_id: Optional[str]) -> Optional[str]:
        """
        Exchange analytics-portal OAuth token for Data Agent token.

        This is the Python equivalent of Go's oauthService.ExchangeToken().

        Args:
            session_id: Session ID containing the user's OIDC id_token

        Returns:
            Data Agent JWT token if successful, None otherwise
        """
        if not session_id:
            session_type = "None" if session_id is None else "empty string"
            logger.warning("No session ID provided for Data Agent token exchange (received: %s)", session_type)
            logger.debug("Data Agent Auth Service: Token exchange requires a valid OIDC session cookie")
            return None

        try:
            # Import here to avoid circular imports
            from app.routes.oidc import oidc_auth_manager

            # Get the user's id_token from Redis session
            logger.info("Data Agent Auth: Looking up session in Redis: %s...", session_id[:8])
            id_token = oidc_auth_manager.session_store.get_session_token(session_id, "id_token")
            logger.info("Data Agent Auth: JWT token from session %s: %s", session_id[:8], "Found" if id_token else "Not found")

            if not id_token:
                logger.warning("No JWT token found in session %s... - Session may be expired or invalid", session_id[:8])
                # Try to get username to provide more context
                try:
                    username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
                    if username:
                        logger.info("Data Agent Auth: Session exists for user '%s' but id_token is missing", username)
                    else:
                        logger.info("Data Agent Auth: Session not found in Redis - likely expired or never created")
                except Exception as lookup_error:
                    logger.debug("Data Agent Auth: Error checking session metadata: %s", lookup_error)
                return None

            # Verify the JWT token
            from app.utils.jwt_utils import verify_token_with_jwk_fallback
            decoded_claims = await verify_token_with_jwk_fallback(id_token)
            logger.info("Data Agent Auth: JWT token verified successfully")
            logger.debug("Data Agent Auth: Decoded JWT claims keys: %s", list(decoded_claims.keys()))

            # Exchange token via OAuth (equivalent to Go's ExchangeToken)
            data_agent_token = await oidc_auth_manager.impersonate_user(
                access_token=id_token,
                upstream_connector_id="dex",
                upstream_client_id=app_config.datagpt_client_id,
                scopes=app_config.oidc_scopes.split(" "),
                add_aud_to_scopes=True,
            )

            logger.info("✅ Successfully exchanged token for Data Agent")
            return data_agent_token

        except Exception as e:
            error_type = type(e).__name__
            logger.exception("❌ Error exchanging token for Data Agent from session %s (type: %s)", session_id[:8], error_type)

            # Provide helpful context based on common error types
            if "timeout" in str(e).lower() or "timed out" in str(e).lower():
                logger.warning("Data Agent Auth: Timeout during token exchange - check network/service availability")
            elif "connection" in str(e).lower():
                logger.warning("Data Agent Auth: Connection error - check Redis/OIDC service connectivity")
            elif "401" in str(e) or "unauthorized" in str(e).lower():
                logger.warning("Data Agent Auth: Unauthorized - JWT token may be expired or invalid")
            elif "403" in str(e) or "forbidden" in str(e).lower():
                logger.warning("Data Agent Auth: Forbidden - user may lack required permissions")
            else:
                logger.debug("Data Agent Auth: Unexpected error type '%s' - see full traceback above", error_type)

            return None
