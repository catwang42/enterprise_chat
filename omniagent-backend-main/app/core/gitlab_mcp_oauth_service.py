"""
GitLab MCP OAuth 2.1 Service with PKCE
Handles OAuth flow with the mcp-gitlab server using PKCE and dynamic client registration.

The mcp-gitlab server is itself an OAuth 2.1 Authorization Server (FastMCP-based) that wraps
GitLab OIDC. Analytics-portal authenticates with mcp-gitlab (not GitLab directly), receiving
an MCP access token that is then passed as a Bearer token when calling mcp-gitlab tools.
"""

import base64
import hashlib
import logging
import secrets
from typing import Optional
from urllib.parse import urlencode

import httpx

from app.core.config import app_config

logger = logging.getLogger(__name__)


class GitLabMCPOAuthService:
    """
    GitLab MCP OAuth 2.1 service with PKCE support.

    mcp-gitlab implements the MCP OAuth 2.1 spec via FastMCP with dynamic client
    registration (RFC 7591) and PKCE (RFC 7636). The portal registers a client
    at runtime and drives the full authorization code flow.
    """

    def __init__(self) -> None:
        self._initialized = False
        self.base_url: str = ""
        self.redirect_uri: str = ""
        self.authorize_url: str = ""
        self.token_url: str = ""
        self.register_url: str = ""

    def _ensure_initialized(self) -> None:
        """Lazily initialize from app config."""
        if self._initialized:
            return

        self.base_url = app_config.mcp_gitlab_url
        self.redirect_uri = app_config.gitlab_mcp_oauth_redirect_uri

        # FastMCP exposes standard OAuth 2.1 endpoints at these paths
        self.authorize_url = f"{self.base_url}/authorize"
        self.token_url = f"{self.base_url}/token"
        self.register_url = f"{self.base_url}/register"

        self._initialized = True

        logger.info("GitLab MCP OAuth Service initialized")
        logger.info("  Base URL: %s", self.base_url)
        logger.info("  Redirect URI: %s", self.redirect_uri)

    async def dynamic_register_client(self) -> str:
        """
        Dynamically register an OAuth client with the mcp-gitlab server (RFC 7591).

        FastMCP has ClientRegistrationOptions(enabled=True), so any redirect URI
        can be registered at runtime without prior configuration on the server side.

        Returns:
            client_id issued by the mcp-gitlab server.

        Raises:
            Exception: If registration fails.
        """
        self._ensure_initialized()

        registration_data = {
            "client_name": "Analytics Portal",
            "redirect_uris": [self.redirect_uri],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",  # public client (PKCE)
        }

        logger.info("Registering dynamic OAuth client with mcp-gitlab...")

        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.register_url,
                json=registration_data,
                headers={"Content-Type": "application/json"},
                timeout=30.0,
            )

            if response.status_code not in (200, 201):
                logger.error(
                    "GitLab MCP client registration failed: %s — %s",
                    response.status_code,
                    response.text,
                )
                response.raise_for_status()

            client_data = response.json()
            client_id = client_data.get("client_id")

            if not client_id:
                raise ValueError(f"No client_id in registration response: {client_data}")

            logger.info("Registered GitLab MCP OAuth client: %s", client_id)
            return client_id

    def generate_pkce_pair(self) -> tuple[str, str]:
        """
        Generate a PKCE S256 code verifier and challenge pair.

        Returns:
            Tuple of (code_verifier, code_challenge).
        """
        self._ensure_initialized()

        code_verifier = (
            base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("utf-8").rstrip("=")
        )
        challenge_bytes = hashlib.sha256(code_verifier.encode("utf-8")).digest()
        code_challenge = (
            base64.urlsafe_b64encode(challenge_bytes).decode("utf-8").rstrip("=")
        )

        return code_verifier, code_challenge

    def get_authorization_url(
        self, state: str, code_challenge: str, client_id: str
    ) -> str:
        """
        Build the mcp-gitlab /authorize URL to redirect the user to.

        Args:
            state: CSRF protection token.
            code_challenge: PKCE S256 code challenge.
            client_id: Client ID from dynamic registration.

        Returns:
            Full authorization URL string.
        """
        self._ensure_initialized()

        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": self.redirect_uri,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": state,
        }

        url = f"{self.authorize_url}?{urlencode(params)}"
        logger.info(
            "Generated GitLab MCP authorization URL (client_id: %s, state: %.10s...)",
            client_id,
            state,
        )
        return url

    async def exchange_code_for_tokens(
        self,
        code: str,
        code_verifier: str,
        client_id: str,
    ) -> dict:
        """
        Exchange an MCP authorization code for an MCP access token.

        The code was issued by the mcp-gitlab server after the user authenticated
        with GitLab OIDC and the server performed its own /callback handling.

        Args:
            code: MCP authorization code from the redirect callback.
            code_verifier: PKCE code verifier (matches the challenge sent in /authorize).
            client_id: Client ID used during authorization.

        Returns:
            Token response dict containing at minimum `access_token`.

        Raises:
            httpx.HTTPError: If the token request fails.
            ValueError: If `access_token` is absent from the response.
        """
        self._ensure_initialized()

        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
            "client_id": client_id,
            "code_verifier": code_verifier,
        }

        logger.info("Exchanging MCP auth code for GitLab MCP access token...")

        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.token_url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )

            if response.status_code != 200:
                logger.error(
                    "GitLab MCP token exchange failed: %s — %s",
                    response.status_code,
                    response.text,
                )
                response.raise_for_status()

            token_data = response.json()

            if "access_token" not in token_data:
                raise ValueError(f"No access_token in response: {token_data}")

            logger.info("Successfully obtained GitLab MCP access token")
            return token_data

    async def refresh_access_token(self, refresh_token: str, client_id: str) -> dict:
        """
        Exchange a refresh token for a new access token at the mcp-gitlab /token endpoint.

        Args:
            refresh_token: The refresh token issued during the initial authorization.
            client_id: The client ID used during the original authorization.

        Returns:
            Token response dict containing at minimum `access_token`.

        Raises:
            httpx.HTTPError: If the refresh request fails.
            ValueError: If `access_token` is absent from the response.
        """
        self._ensure_initialized()

        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        }

        logger.info("Refreshing GitLab MCP access token...")

        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.token_url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )

            if response.status_code != 200:
                logger.error(
                    "GitLab MCP token refresh failed: %s — %s",
                    response.status_code,
                    response.text,
                )
                response.raise_for_status()

            token_data = response.json()

            if "access_token" not in token_data:
                raise ValueError(f"No access_token in refresh response: {token_data}")

            logger.info("Successfully refreshed GitLab MCP access token")
            return token_data

    def get_well_known_url(self) -> str:
        """Return the OAuth 2.0 Authorization Server Metadata URL for mcp-gitlab."""
        self._ensure_initialized()
        return f"{self.base_url}/.well-known/oauth-authorization-server"

    def reset(self) -> None:
        """Reset initialization state (useful for testing)."""
        self._initialized = False


# Global singleton instance
gitlab_mcp_oauth_service = GitLabMCPOAuthService()
