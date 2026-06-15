"""
Google Workspace (corp-gws-mcp) MCP OAuth 2.1 Service
Handles MCP OAuth flow with corp-gws-mcp server using PKCE + dynamic client registration.
Mirrors gitlab_mcp_oauth_service.py — corp-gws-mcp uses JumpCloud SSO (not Google OAuth directly).
"""

import base64
import hashlib
import logging
import secrets
from urllib.parse import urlencode, urlparse

import httpx

from app.core.config import app_config

logger = logging.getLogger(__name__)


class CorpGWSMCPOAuthService:
    """
    corp-gws-mcp OAuth 2.1 service with PKCE + dynamic client registration.

    corp-gws-mcp is a Enterprise-managed MCP server that handles Google OAuth internally
    via JumpCloud SSO. analytics-portal never directly hits Google OAuth endpoints.
    This service drives corp-gws-mcp's own MCP OAuth 2.1 authorization server.
    Mirrors GitLabMCPOAuthService pattern exactly.

    # TODO: extract to BaseMCPOAuthRouter when refactoring shared OAuth structure
    """

    def __init__(self):
        self._initialized = False
        self.base_url = None
        self._authorization_endpoint = None
        self._token_endpoint = None
        self._registration_endpoint = None

    def _ensure_initialized(self):
        if self._initialized:
            return
        self.base_url = app_config.mcp_corp_gws_url
        self._initialized = True
        logger.info("CorpGWSMCPOAuthService initialized with base_url: %s", self.base_url)

    def get_well_known_url(self) -> str:
        self._ensure_initialized()
        return f"{self.base_url}/.well-known/oauth-authorization-server"

    def _to_internal(self, url: str | None) -> str | None:
        """Rewrite a public endpoint URL to use the internal mesh base URL.

        The well-known discovery response advertises public-facing URLs (e.g.
        https://corp-gws-mcp.stg.mngd.int.example-tools.net/token), but server-to-server
        calls from the pod should stay on the internal mesh to avoid unnecessary
        external routing. Only the path is kept from the discovered URL.
        """
        if not url:
            return url
        parsed = urlparse(url)
        internal = urlparse(self.base_url)
        rewritten = parsed._replace(scheme=internal.scheme, netloc=internal.netloc).geturl()
        logger.debug("corp-gws-mcp endpoint rewritten: %s -> %s", url, rewritten)
        return rewritten

    async def discover_endpoints(self) -> dict:
        """Fetch OAuth 2.0 Authorization Server Metadata from well-known URL."""
        self._ensure_initialized()
        url = self.get_well_known_url()
        logger.debug("corp-gws-mcp: discovering endpoints from %s", url)
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=10.0)
            response.raise_for_status()
            metadata = response.json()
            logger.debug("corp-gws-mcp: discovery response: %s", metadata)
            # authorization_endpoint is kept as-is: it's a browser redirect, needs the public URL
            self._authorization_endpoint = metadata["authorization_endpoint"]
            # token and registration are server-to-server: rewrite to internal mesh
            self._token_endpoint = self._to_internal(metadata["token_endpoint"])
            self._registration_endpoint = self._to_internal(metadata.get("registration_endpoint"))
            logger.info(
                "corp-gws-mcp OAuth endpoints discovered — auth: %s | token: %s | register: %s",
                self._authorization_endpoint,
                self._token_endpoint,
                self._registration_endpoint,
            )
            return metadata

    async def dynamic_register_client(self, redirect_uri: str) -> dict:
        """Register a dynamic OAuth client (RFC 7591). Returns client_id."""
        self._ensure_initialized()
        if not self._registration_endpoint:
            await self.discover_endpoints()
        data = {
            "client_name": "analytics-portal",
            "redirect_uris": [redirect_uri],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",  # public client (PKCE)
        }
        logger.debug("corp-gws-mcp: registering client at %s with data: %s", self._registration_endpoint, data)
        async with httpx.AsyncClient() as client:
            response = await client.post(self._registration_endpoint, json=data, timeout=15.0)
            logger.debug("corp-gws-mcp: registration response [%s]: %s", response.status_code, response.text)
            response.raise_for_status()
            return response.json()

    def generate_pkce_pair(self) -> tuple[str, str]:
        """Generate PKCE S256 code_verifier and code_challenge."""
        code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
        digest = hashlib.sha256(code_verifier.encode()).digest()
        code_challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        return code_verifier, code_challenge

    async def get_authorization_url(self, client_id: str, redirect_uri: str, state: str, code_challenge: str) -> str:
        """Build the authorization URL to redirect the user to."""
        if not self._authorization_endpoint:
            await self.discover_endpoints()
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{self._authorization_endpoint}?{urlencode(params)}"

    async def exchange_code_for_tokens(self, code: str, client_id: str, redirect_uri: str, code_verifier: str) -> dict:
        """Exchange authorization code for access + refresh tokens."""
        if not self._token_endpoint:
            await self.discover_endpoints()
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
        }
        logger.debug("corp-gws-mcp: exchanging code at %s with client_id=%s redirect_uri=%s", self._token_endpoint, client_id, redirect_uri)
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self._token_endpoint,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )
            logger.debug("corp-gws-mcp: token exchange response [%s]: %s", response.status_code, response.text)
            response.raise_for_status()
            token_data = response.json()
            if "access_token" not in token_data:
                raise ValueError(f"No access_token in token response: {token_data}")
            logger.info("corp-gws-mcp: successfully exchanged code for tokens")
            return token_data

    async def refresh_access_token(self, refresh_token: str, client_id: str) -> dict:
        """Use refresh token to obtain a new access token."""
        if not self._token_endpoint:
            await self.discover_endpoints()
        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        }
        logger.debug("corp-gws-mcp: refreshing token at %s with client_id=%s", self._token_endpoint, client_id)
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self._token_endpoint,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )
            logger.debug("corp-gws-mcp: token refresh response [%s]: %s", response.status_code, response.text)
            if response.status_code != 200:
                logger.warning("corp-gws-mcp token refresh failed: %s", response.status_code)
                return {}
            token_data = response.json()
            if "access_token" not in token_data:
                raise ValueError(f"No access_token in refresh response: {token_data}")
            logger.info("corp-gws-mcp: successfully refreshed access token")
            return token_data

    def reset(self) -> None:
        self._initialized = False


corp_gws_mcp_oauth_service = CorpGWSMCPOAuthService()
