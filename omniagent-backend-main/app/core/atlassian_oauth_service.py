"""
Atlassian Rovo MCP OAuth 2.0 Service with PKCE
Handles OAuth flow with Atlassian Rovo MCP server using PKCE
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


class AtlassianOAuthService:
    """
    Atlassian Rovo MCP OAuth service with PKCE support
    
    Atlassian Rovo MCP uses OAuth 2.0 with PKCE for secure authentication.
    """
    
    def __init__(self):
        """Initialize Atlassian OAuth service lazily"""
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
        self.client_id_base = app_config.atlassian_client_id
        self.base_url = app_config.mcp_atlassian_url  # https://mcp.atlassian.com
        self.redirect_uri = app_config.atlassian_oauth_redirect_uri
        self.mcp_resource = app_config.mcp_atlassian_url
        
        # OAuth endpoints for Atlassian Rovo MCP
        # Discovered via OAuth 2.0 Authorization Server Metadata
        # https://mcp.atlassian.com/.well-known/oauth-authorization-server
        self.authorize_url = f"{self.base_url}/v1/authorize"  # NOT /v1/auth/authorize
        self.token_url = "https://cf.mcp.atlassian.com/v1/token"  # Different subdomain
        self.register_url = "https://cf.mcp.atlassian.com/v1/register"  # Dynamic client registration
        
        self._initialized = True
        
        logger.info(f"✅ Atlassian OAuth Service initialized:")
        logger.info(f"   Client ID Base: {self.client_id_base}")
        logger.info(f"   Base URL: {self.base_url}")
        logger.info(f"   Redirect URI: {self.redirect_uri}")
        logger.info(f"   MCP Resource: {self.mcp_resource}")
    
    def generate_dynamic_client_id(self) -> str:
        """
        Generate a client ID for Atlassian OAuth.
        
        Note: This method is deprecated in favor of dynamic_register_client()
        which uses Atlassian's Dynamic Client Registration endpoint.
        
        Returns:
            Client ID for OAuth flow
        """
        self._ensure_initialized()
        return self.client_id_base
    
    async def dynamic_register_client(self) -> str:
        """
        Dynamically register an OAuth client with Atlassian.
        
        Atlassian Rovo MCP supports RFC 7591 Dynamic Client Registration.
        This eliminates the need for manual client registration.
        
        Returns:
            Generated client_id from Atlassian
            
        Raises:
            Exception: If registration fails
        """
        self._ensure_initialized()
        
        try:
            registration_data = {
                "client_name": f"Analytics Portal ({self.client_id_base})",
                "redirect_uris": [self.redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none"  # Public client (PKCE)
            }
            
            logger.info(f"🔄 Registering dynamic OAuth client with Atlassian...")
            # Do not log registration_data - payload + response contain client_secret.
            logger.debug(
                f"Registration data keys: {sorted(registration_data.keys())}, "
                f"grant_types={registration_data.get('grant_types')}"
            )
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.register_url,
                    json=registration_data,
                    headers={"Content-Type": "application/json"},
                    timeout=30.0
                )
                
                if response.status_code != 200 and response.status_code != 201:
                    # Response body may include client_secret on success paths or leak
                    # sensitive error detail - never log response.text here.
                    logger.error(
                        f"❌ Atlassian client registration failed: status={response.status_code}, "
                        f"body_len={len(response.text or '')}"
                    )
                    response.raise_for_status()

                client_data = response.json()
                client_id = client_data.get("client_id")

                if not client_id:
                    # Log only the shape of the response, not its values (contains client_secret).
                    logger.error(
                        f"❌ No client_id in registration response. Keys: {sorted(client_data.keys())}"
                    )
                    raise ValueError("No client_id in registration response")
                
                logger.info(f"✅ Successfully registered OAuth client: {client_id}")
                return client_id
                
        except httpx.HTTPError as e:
            logger.error(f"❌ HTTP error during Atlassian client registration: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error during Atlassian client registration: {e}", exc_info=True)
            raise
    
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
        Get Atlassian OAuth authorization URL with PKCE
        
        Args:
            state: CSRF protection state parameter
            code_challenge: PKCE code challenge
            client_id: Client ID for this OAuth flow
            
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
            "state": state
        }
        
        # Add resource parameter if MCP server URL is specified
        if self.mcp_resource:
            params["resource"] = self.mcp_resource
        
        url = f"{self.authorize_url}?{urlencode(params)}"
        logger.info(f"Generated Atlassian OAuth authorization URL (client_id: {client_id}, state: {state[:10]}...)")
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
            client_id: Client ID used in authorization
            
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
            
            logger.info(f"🔄 Exchanging authorization code for Atlassian access token...")
            logger.debug(f"Token exchange params: client_id={client_id}, redirect_uri={self.redirect_uri}")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.token_url,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30.0
                )
                
                if response.status_code != 200:
                    # Never log response.text on token-exchange - a successful token response is
                    # JSON containing access_token/refresh_token values.
                    logger.error(
                        f"❌ Atlassian token exchange failed: status={response.status_code}, "
                        f"body_len={len(response.text or '')}"
                    )
                    response.raise_for_status()

                token_data = response.json()

                if "access_token" not in token_data:
                    logger.error(
                        f"❌ No access_token in token response. Keys: {sorted(token_data.keys())}"
                    )
                    raise ValueError("No access_token in response")

                logger.info("✅ Successfully obtained Atlassian access token")
                
                return token_data
                
        except httpx.HTTPError as e:
            logger.error(f"❌ HTTP error during Atlassian token exchange: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error during Atlassian token exchange: {e}", exc_info=True)
            raise
    
    async def refresh_token(self, refresh_token: str, client_id: str) -> Optional[dict]:
        """
        Refresh Atlassian access token
        
        Args:
            refresh_token: Refresh token
            client_id: Client ID used in authorization
            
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
            
            logger.info("🔄 Refreshing Atlassian access token...")
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.token_url,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30.0
                )
                
                if response.status_code != 200:
                    logger.warning(f"⚠️ Atlassian token refresh failed: {response.status_code}")
                    return None
                
                token_data = response.json()
                logger.info("✅ Successfully refreshed Atlassian access token")
                return token_data
                
        except Exception as e:
            logger.error(f"❌ Error refreshing Atlassian token: {e}")
            return None


# Global instance
atlassian_oauth_service = AtlassianOAuthService()
