"""
Glean OAuth 2.0 Service with PKCE
Handles OAuth flow with Glean MCP server using PKCE (no client secret required)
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


class GleanOAuthService:
    """
    Glean OAuth service with PKCE support
    
    Glean MCP uses dynamic client registration with PKCE, eliminating the need for
    pre-registered client IDs and secrets.
    """
    
    def __init__(self):
        """Initialize Glean OAuth service lazily"""
        self._initialized = False
        self.client_id = None
        self.base_url = None
        self.redirect_uri = None
        self.mcp_resource = None
        self.authorize_url = None
        self.token_url = None
    
    def _ensure_initialized(self):
        """Ensure service is initialized with config values"""
        if self._initialized:
            return
        
        # Use environment-specific base for client_id (e.g., "analytics-portal-dev")
        self.client_id_base = app_config.glean_client_id
        self.base_url = app_config.mcp_glean_url  # Same URL for both MCP and OAuth
        self.redirect_uri = app_config.glean_oauth_redirect_uri
        self.mcp_resource = app_config.mcp_glean_url
        
        # OAuth endpoints
        self.authorize_url = f"{self.base_url}/oauth/authorize"
        self.token_url = f"{self.base_url}/oauth/token"
        
        self._initialized = True
        
        logger.info(f"✅ Glean OAuth Service initialized:")
        logger.info(f"   Client ID Base: {self.client_id_base}")
        logger.info(f"   Base URL: {self.base_url}")
        logger.info(f"   Redirect URI: {self.redirect_uri}")
        logger.info(f"   MCP Resource: {self.mcp_resource}")
    
    def generate_dynamic_client_id(self) -> str:
        """
        Generate a client ID for Glean OAuth.
        
        For now, using the base client_id without dynamic suffix.
        Glean may require pre-registered OAuth clients.
        
        Returns:
            Client ID for OAuth flow
        """
        # Try without dynamic suffix first
        # If Glean requires whitelisting, we'll need to register "analytics-portal-dev"
        return self.client_id_base
    
    def generate_pkce_pair(self) -> tuple[str, str]:
        """
        Generate PKCE code verifier and challenge
        
        Returns:
            Tuple of (code_verifier, code_challenge)
        """
        self._ensure_initialized()
        
        # Generate code verifier (43-128 characters, URL-safe)
        code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode('utf-8').rstrip('=')
        
        # Generate code challenge (SHA256 hash of verifier)
        challenge_bytes = hashlib.sha256(code_verifier.encode('utf-8')).digest()
        code_challenge = base64.urlsafe_b64encode(challenge_bytes).decode('utf-8').rstrip('=')
        
        return code_verifier, code_challenge
    
    def get_authorization_url(self, state: str, code_challenge: str, client_id: str) -> str:
        """
        Get Glean OAuth authorization URL with PKCE
        
        Args:
            state: CSRF protection state parameter
            code_challenge: PKCE code challenge
            client_id: Dynamic client ID generated for this session
            
        Returns:
            Authorization URL to redirect user to
        """
        self._ensure_initialized()
        
        params = {
            "response_type": "code",
            "client_id": client_id,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "redirect_uri": self.redirect_uri,
            "resource": self.mcp_resource,
            "state": state
        }
        
        url = f"{self.authorize_url}?{urlencode(params)}"
        logger.info(f"Generated Glean OAuth authorization URL (client_id: {client_id}, state: {state[:10]}...)")
        return url
    
    async def exchange_code_for_tokens(
        self, 
        code: str, 
        code_verifier: str,
        client_id: str
    ) -> dict:
        """
        Exchange authorization code for access token using PKCE
        
        Args:
            code: Authorization code from callback
            code_verifier: PKCE code verifier
            client_id: Dynamic client ID used in authorization
            
        Returns:
            Token data dictionary containing access_token and metadata
            
        Raises:
            HTTPException: If token exchange fails
        """
        self._ensure_initialized()
        
        try:
            data = {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.redirect_uri,
                "client_id": client_id,
                "code_verifier": code_verifier
            }
            
            logger.info(f"🔄 Exchanging authorization code for Glean access token...")
            logger.debug(f"Token exchange params: client_id={client_id}, redirect_uri={self.redirect_uri}")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.token_url,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30.0
                )
                
                if response.status_code != 200:
                    # Never log response.text on token-exchange - it contains access_token values.
                    logger.error(
                        f"❌ Glean token exchange failed: status={response.status_code}, "
                        f"body_len={len(response.text or '')}"
                    )
                    response.raise_for_status()

                token_data = response.json()

                if "access_token" not in token_data:
                    logger.error(
                        f"❌ No access_token in token response. Keys: {sorted(token_data.keys())}"
                    )
                    raise ValueError("No access_token in response")

                logger.info("✅ Successfully obtained Glean access token")
                
                return token_data
                
        except httpx.HTTPError as e:
            logger.error(f"❌ HTTP error during Glean token exchange: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error during Glean token exchange: {e}", exc_info=True)
            raise
    
    async def refresh_token(self, refresh_token: str, client_id: str) -> Optional[dict]:
        """
        Refresh Glean access token
        
        Args:
            refresh_token: Refresh token
            client_id: Dynamic client ID used in authorization
            
        Returns:
            New token data or None if refresh fails
        """
        self._ensure_initialized()
        
        try:
            data = {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id
            }
            
            logger.info("🔄 Refreshing Glean access token...")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.token_url,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30.0
                )
                
                if response.status_code != 200:
                    logger.warning(f"⚠️ Glean token refresh failed: {response.status_code}")
                    return None
                
                token_data = response.json()
                logger.info("✅ Successfully refreshed Glean access token")
                return token_data
                
        except Exception as e:
            logger.error(f"❌ Error refreshing Glean token: {e}")
            return None


# Global instance
glean_oauth_service = GleanOAuthService()

