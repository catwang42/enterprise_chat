"""
Google OAuth 2.0 Service for Analytics Portal
Handles OAuth flow, token management, and Google API client creation
"""

import base64
import hashlib
import logging
import secrets
from typing import Any, Dict, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import app_config

logger = logging.getLogger(__name__)


class GoogleOAuthService:
    """Service for handling Google OAuth 2.0 authentication and API access"""

    def __init__(self):
        self.client_id = app_config.google_oauth_client_id
        self.client_secret = app_config.google_oauth_client_secret
        self.redirect_uri = app_config.google_oauth_redirect_uri
        self.scopes = app_config.google_oauth_scopes.split(",")

        if not all([self.client_id, self.client_secret, self.redirect_uri]):
            logger.warning("Google OAuth configuration incomplete. Some features may not work.")

    def generate_pkce_pair(self) -> tuple[str, str]:
        """
        Generate PKCE code verifier and challenge for secure OAuth flow

        Returns:
            Tuple of (code_verifier, code_challenge)
        """
        # Generate code verifier (43-128 characters, URL-safe)
        code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode('utf-8').rstrip('=')

        # Generate code challenge (SHA256 hash of verifier)
        challenge_bytes = hashlib.sha256(code_verifier.encode('utf-8')).digest()
        code_challenge = base64.urlsafe_b64encode(challenge_bytes).decode('utf-8').rstrip('=')

        return code_verifier, code_challenge

    def get_authorization_url(self, state: Optional[str] = None, redirect_uri: Optional[str] = None, code_challenge: Optional[str] = None) -> str:
        """
        Generate the Google OAuth authorization URL with PKCE support

        Args:
            state: Optional state parameter for CSRF protection
            redirect_uri: Optional custom redirect URI (defaults to configured redirect_uri)
            code_challenge: Optional PKCE code challenge for secure OAuth flow

        Returns:
            Authorization URL for redirecting users
        """
        try:
            # Use custom redirect_uri if provided, otherwise use default
            target_redirect_uri = redirect_uri or self.redirect_uri

            flow = Flow.from_client_config(
                {
                    "web": {
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                        "token_uri": "https://oauth2.googleapis.com/token",
                        "redirect_uris": [target_redirect_uri]
                    }
                },
                scopes=self.scopes
            )
            flow.redirect_uri = target_redirect_uri

            auth_params = {
                "access_type": "offline",
                "include_granted_scopes": "true",
                "state": state,
                "prompt": "consent"  # Force consent to get refresh token
            }

            # Add PKCE parameters if code_challenge is provided
            if code_challenge:
                auth_params["code_challenge"] = code_challenge
                auth_params["code_challenge_method"] = "S256"

            authorization_url, _ = flow.authorization_url(**auth_params)

            return authorization_url

        except Exception as e:
            logger.error(f"Error generating authorization URL: {e}")
            raise

    def exchange_code_for_tokens(self, authorization_code: str, state: Optional[str] = None, redirect_uri: Optional[str] = None, code_verifier: Optional[str] = None) -> Dict[str, Any]:
        """
        Exchange authorization code for access and refresh tokens with PKCE support

        Args:
            authorization_code: Authorization code from Google
            state: State parameter for validation
            redirect_uri: Optional custom redirect URI (must match the one used in authorization)
            code_verifier: Optional PKCE code verifier for secure OAuth flow

        Returns:
            Dictionary containing token information
        """
        try:
            target_redirect_uri = redirect_uri or self.redirect_uri

            flow = Flow.from_client_config(
                {
                    "web": {
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                        "token_uri": "https://oauth2.googleapis.com/token",
                        "redirect_uris": [target_redirect_uri]
                    }
                },
                scopes=self.scopes,
                state=state
            )
            flow.redirect_uri = target_redirect_uri

            # Exchange code for tokens with PKCE support
            if code_verifier:
                flow.fetch_token(code=authorization_code, code_verifier=code_verifier)
            else:
                flow.fetch_token(code=authorization_code)

            credentials = flow.credentials

            return {
                "access_token": credentials.token,
                "refresh_token": credentials.refresh_token,
                "expires_at": credentials.expiry.isoformat() if credentials.expiry else None,
                "scopes": credentials.scopes,
                "token_type": "Bearer"
            }

        except Exception as e:
            logger.error(f"Error exchanging code for tokens: {e}")
            raise

    def refresh_access_token(self, refresh_token: str) -> Dict[str, Any]:
        """
        Refresh an expired access token using refresh token
        
        Args:
            refresh_token: Valid refresh token
            
        Returns:
            Dictionary containing new token information
        """
        try:
            credentials = Credentials(
                token=None,
                refresh_token=refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=self.client_id,
                client_secret=self.client_secret
            )

            # Refresh the token
            credentials.refresh(Request())

            return {
                "access_token": credentials.token,
                "refresh_token": credentials.refresh_token,
                "expires_at": credentials.expiry.isoformat() if credentials.expiry else None,
                "scopes": credentials.scopes,
                "token_type": "Bearer"
            }

        except Exception as e:
            logger.error(f"Error refreshing access token: {e}")
            raise

    def get_user_info(self, access_token: str) -> Dict[str, Any]:
        """
        Get user information from Google using access token
        
        Args:
            access_token: Valid access token
            
        Returns:
            Dictionary containing user information
        """
        try:
            credentials = Credentials(token=access_token)
            service = build("oauth2", "v2", credentials=credentials)

            user_info = service.userinfo().get().execute()
            return user_info

        except HttpError as e:
            logger.error(f"Error getting user info: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error getting user info: {e}")
            raise

    def get_drive_service(self, access_token: str, refresh_token: Optional[str] = None):
        """
        Create Google Drive service client
        
        Args:
            access_token: Valid access token
            refresh_token: Optional refresh token for automatic token refresh
            
        Returns:
            Google Drive service client
        """
        try:
            # Create credentials with all necessary fields for token refresh
            credentials = Credentials(
                token=access_token,
                refresh_token=refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=self.client_id,
                client_secret=self.client_secret
            )
            return build("drive", "v3", credentials=credentials)

        except Exception as e:
            logger.error(f"Error creating Drive service: {e}")
            raise

    def get_sheets_service(self, access_token: str, refresh_token: Optional[str] = None):
        """
        Create Google Sheets service client
        
        Args:
            access_token: Valid access token
            refresh_token: Optional refresh token for automatic token refresh
            
        Returns:
            Google Sheets service client
        """
        try:
            # Create credentials with all necessary fields for token refresh
            credentials = Credentials(
                token=access_token,
                refresh_token=refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=self.client_id,
                client_secret=self.client_secret
            )
            return build("sheets", "v4", credentials=credentials)

        except Exception as e:
            logger.error(f"Error creating Sheets service: {e}")
            raise

    def revoke_token(self, token: str) -> bool:
        """
        Revoke a Google OAuth token
        
        Args:
            token: Token to revoke (access or refresh token)
            
        Returns:
            True if successful, False otherwise
        """
        try:
            credentials = Credentials(token=token)
            credentials.revoke(Request())
            return True

        except Exception as e:
            logger.error(f"Error revoking token: {e}")
            return False


# Global instance
google_oauth_service = GoogleOAuthService()
