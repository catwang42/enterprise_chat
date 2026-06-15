"""
PDW Redshift OAuth 2.0 Service with PKCE
Implements authorization-code + PKCE against MCP-PDW Redshift.
"""

import base64
import hashlib
import logging
import secrets
from urllib.parse import urlencode
from typing import Optional

import httpx

from app.core.config import app_config

logger = logging.getLogger(__name__)


class PDWRedshiftOAuthService:
    """
    PDW Redshift OAuth service with PKCE support.
    """
    
    def __init__(self) -> None:
        self._initialized = False
        self.base_url: Optional[str] = None
        self.redirect_uri: Optional[str] = None
        self.authorize_url: Optional[str] = None
        self.token_url: Optional[str] = None
    
    def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        self.base_url = app_config.mcp_pdw_redshift_url
        self.redirect_uri = getattr(app_config, "pdw_redshift_oauth_redirect_uri", "")
        self.authorize_url = f"{self.base_url.rstrip('/')}/authorize"
        self.token_url = f"{self.base_url.rstrip('/')}/token"
        self._initialized = True
        logger.info("✅ PDW Redshift OAuth Service initialized")
        logger.info(f"   Base URL: {self.base_url}")
        logger.info(f"   Redirect URI: {self.redirect_uri}")
    
    def generate_pkce_pair(self) -> tuple[str, str]:
        """
        Generate PKCE verifier and challenge.
        """
        self._ensure_initialized()
        code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("utf-8").rstrip("=")
        challenge_bytes = hashlib.sha256(code_verifier.encode("utf-8")).digest()
        code_challenge = base64.urlsafe_b64encode(challenge_bytes).decode("utf-8").rstrip("=")
        return code_verifier, code_challenge
    
    def get_authorization_url(self, client_id: str, state: str, code_challenge: str) -> str:
        """
        Build authorization URL.
        PDW Redshift requires scope=user (per documentation).
        """
        self._ensure_initialized()
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": self.redirect_uri,
            "scope": "user",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        url = f"{self.authorize_url}?{urlencode(params)}"
        logger.info("🔗 Generated PDW Redshift authorization URL")
        return url
    
    async def exchange_code_for_tokens(
        self,
        code: str,
        code_verifier: str,
        client_id: str,
    ) -> dict:
        """
        Exchange authorization code for access token at /token.
        """
        self._ensure_initialized()
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
            "redirect_uri": self.redirect_uri,
            "code_verifier": code_verifier,
        }
        logger.info("🔄 Exchanging authorization code for PDW Redshift access token...")
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.token_url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )
            if response.status_code != 200:
                # Never log response.text - token-exchange responses contain access_token values.
                logger.error(
                    f"❌ PDW Redshift token exchange failed: status={response.status_code}, "
                    f"body_len={len(response.text or '')}"
                )
                response.raise_for_status()
            token_data = response.json()
            if "access_token" not in token_data:
                raise ValueError("No access_token in PDW Redshift token response")
            logger.info("✅ PDW Redshift access token obtained")
            return token_data
    
    async def refresh_token(self, refresh_token: str, client_id: str) -> Optional[dict]:
        """
        Refresh access token if supported.
        """
        self._ensure_initialized()
        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        }
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.token_url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )
            if response.status_code != 200:
                logger.warning(f"⚠️ PDW Redshift token refresh failed: {response.status_code}")
                return None
            return response.json()


pdw_redshift_oauth_service = PDWRedshiftOAuthService()


