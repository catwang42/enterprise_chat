"""
Slack MCP OAuth 2.0 Service
Handles OAuth flow with Slack MCP server using confidential client (client_secret)
"""

import logging
from urllib.parse import urlencode

import httpx

from app.core.config import app_config

logger = logging.getLogger(__name__)


class SlackMCPOAuthService:
    """
    Slack MCP OAuth service with confidential client authentication.

    Unlike Atlassian (PKCE + dynamic registration), Slack uses a pre-registered
    app with a static client_id + client_secret (confidential client).
    """

    def __init__(self):
        self._initialized = False
        self.client_id = None
        self.client_secret = None
        self.redirect_uri = None
        self.authorize_url = None
        self.token_url = None

    def _ensure_initialized(self):
        if self._initialized:
            return

        self.client_id = app_config.slack_client_id
        self.client_secret = app_config.slack_client_secret
        self.redirect_uri = app_config.slack_oauth_redirect_uri

        # Slack OAuth 2.0 endpoints
        # Discovery: https://mcp.slack.com/.well-known/oauth-authorization-server
        self.authorize_url = "https://slack.com/oauth/v2_user/authorize"
        self.token_url = "https://slack.com/api/oauth.v2.user.access"

        self._initialized = True

        logger.info("Slack OAuth Service initialized:")
        logger.info(f"   Client ID: {self.client_id}")
        logger.info(f"   Redirect URI: {self.redirect_uri}")

    def get_authorization_url(self, state: str, scopes: str) -> str:
        """
        Get Slack OAuth authorization URL.

        Args:
            state: CSRF protection state parameter
            scopes: Space-separated list of OAuth scopes

        Returns:
            Authorization URL to redirect user to
        """
        self._ensure_initialized()

        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "state": state,
            "scope": scopes,
        }

        url = f"{self.authorize_url}?{urlencode(params)}"
        logger.info(f"Generated Slack OAuth authorization URL (state: {state[:10]}...)")
        return url

    async def exchange_code_for_tokens(self, code: str) -> dict:
        """
        Exchange authorization code for access token using client_secret.

        Slack uses confidential client auth: client_id + client_secret are sent
        in the token exchange request body (not PKCE).

        Args:
            code: Authorization code from callback

        Returns:
            Token data dictionary containing authed_user.access_token

        Raises:
            HTTPException: If token exchange fails
        """
        self._ensure_initialized()

        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }

        logger.info("Exchanging authorization code for Slack access token...")

        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.token_url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )

            if response.status_code != 200:
                # Never log response.text - contains xoxp-/xoxb- tokens on success paths.
                logger.error(
                    f"Slack token exchange HTTP failed: status={response.status_code}, "
                    f"body_len={len(response.text or '')}"
                )
                response.raise_for_status()

            token_data = response.json()

            # Slack returns {"ok": true/false, "access_token": "xoxp-...", "token_type": "user", ...}
            if not token_data.get("ok"):
                error = token_data.get("error", "unknown")
                logger.error(f"Slack token exchange failed: {error}")
                raise ValueError(f"Slack OAuth error: {error}")

            access_token = token_data.get("access_token")

            if not access_token:
                logger.error(
                    f"No access_token in Slack response. Keys: {sorted(token_data.keys())}"
                )
                raise ValueError("No access_token in Slack response")

            logger.info(f"Successfully obtained Slack access token (length: {len(access_token)})")

            return token_data

    async def refresh_token(self, refresh_token_value: str) -> dict | None:
        """
        Refresh Slack access token.

        Args:
            refresh_token_value: Refresh token

        Returns:
            New token data or None if refresh fails
        """
        self._ensure_initialized()

        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token_value,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }

        logger.info("Refreshing Slack access token...")

        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.token_url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )

            if response.status_code != 200:
                logger.warning(f"Slack token refresh failed: {response.status_code}")
                return None

            token_data = response.json()

            if not token_data.get("ok"):
                logger.warning(f"Slack token refresh error: {token_data.get('error')}")
                return None

            logger.info("Successfully refreshed Slack access token")
            return token_data


# Global instance
slack_mcp_oauth_service = SlackMCPOAuthService()
