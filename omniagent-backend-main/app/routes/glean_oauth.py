"""
Glean OAuth 2.0 Routes for Analytics Portal
Handles OAuth flow endpoints with PKCE (no client secret required)
"""

import logging

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from starlette.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_500_INTERNAL_SERVER_ERROR,
)

from app.core.config import app_config
from app.core.glean_oauth_service import glean_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/glean", tags=["Glean OAuth"])


class CallbackRequest(BaseModel):
    code: str
    state: str


def _get_popup_success_html(code: str, state: str) -> str:
    """
    Generate HTML for successful OAuth popup flow
    Sends auth code to parent window and closes popup
    """
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Glean Authentication Successful</title>
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                margin: 0;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
            }}
            .container {{
                text-align: center;
                padding: 2rem;
                background: rgba(255, 255, 255, 0.1);
                border-radius: 16px;
                backdrop-filter: blur(10px);
            }}
            .checkmark {{
                font-size: 64px;
                margin-bottom: 1rem;
                animation: scale-in 0.3s ease-out;
            }}
            @keyframes scale-in {{
                from {{ transform: scale(0); }}
                to {{ transform: scale(1); }}
            }}
            h1 {{
                margin: 0 0 0.5rem 0;
                font-size: 24px;
            }}
            p {{
                margin: 0;
                opacity: 0.9;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="checkmark">✓</div>
            <h1>Authentication Successful</h1>
            <p>You can close this window</p>
        </div>
        <script>
            // Notify parent window of success
            if (window.opener && !window.opener.closed) {{
                console.log('[Glean OAuth] Sending success message to parent window');
                window.opener.postMessage(
                    {{ type: 'glean-oauth-success' }},
                    window.location.origin
                );
                console.log('[Glean OAuth] Success message sent');
            }} else {{
                console.error('[Glean OAuth] Parent window not available');
            }}
            // Auto-close after a longer delay to ensure message is received
            setTimeout(() => {{
                console.log('[Glean OAuth] Closing popup window');
                window.close();
            }}, 2500);
        </script>
    </body>
    </html>
    """


def _get_popup_error_html(error: str) -> str:
    """Generate HTML for OAuth popup error"""
    error_messages = {
        "access_denied": "You denied access to Glean",
        "invalid_state": "Security validation failed. Please try again.",
        "oauth_callback_failed": "Failed to complete authentication. Please try again."
    }
    message = error_messages.get(error, f"Authentication error: {error}")
    
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Glean Authentication Failed</title>
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                margin: 0;
                background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
                color: white;
            }}
            .container {{
                text-align: center;
                padding: 2rem;
                background: rgba(255, 255, 255, 0.1);
                border-radius: 16px;
                backdrop-filter: blur(10px);
            }}
            .error-icon {{
                font-size: 64px;
                margin-bottom: 1rem;
                animation: shake 0.5s ease-out;
            }}
            @keyframes shake {{
                0%, 100% {{ transform: translateX(0); }}
                25% {{ transform: translateX(-10px); }}
                75% {{ transform: translateX(10px); }}
            }}
            h1 {{
                margin: 0 0 0.5rem 0;
                font-size: 24px;
            }}
            p {{
                margin: 0;
                opacity: 0.9;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="error-icon">✗</div>
            <h1>Authentication Failed</h1>
            <p>{message}</p>
        </div>
        <script>
            // Send error to parent window
            if (window.opener) {{
                window.opener.postMessage(
                    {{
                        type: 'glean-oauth-error',
                        error: '{error}'
                    }},
                    window.location.origin
                );
            }}
            // Auto-close after delay
            setTimeout(() => {{
                window.close();
            }}, 3000);
        </script>
    </body>
    </html>
    """


@router.get("/login")
async def glean_login(
    request: Request,
    popup: bool = Query(False, description="Whether this is a popup OAuth flow")
):
    """
    Initiate Glean OAuth login flow with OAuth Discovery and Dynamic Client Registration
    
    This implementation follows:
    - RFC 8414: OAuth 2.0 Authorization Server Metadata Discovery
    - RFC 7591: OAuth 2.0 Dynamic Client Registration Protocol
    - RFC 7636: PKCE (Proof Key for Code Exchange)
    
    Args:
        request: FastAPI request object
        popup: Whether this is a popup OAuth flow
        
    Returns:
        Redirect to Glean OAuth authorization URL
    """
    try:
        # Get session ID from auth-session cookie
        session_id = request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="User must be logged in first"
            )
        
        # Get or register OAuth client (with discovery)
        from app.services.glean_oauth_discovery import get_or_register_client
        
        redirect_uri = app_config.glean_oauth_redirect_uri
        client_id, oauth_config = await get_or_register_client(session_id, redirect_uri)
        
        # Generate PKCE pair
        code_verifier, code_challenge = glean_oauth_service.generate_pkce_pair()
        
        # Generate state parameter for CSRF protection
        import secrets
        state = secrets.token_urlsafe(32)
        
        # Store OAuth data in session
        request.session["glean_oauth_state"] = state
        request.session["glean_oauth_code_verifier"] = code_verifier
        request.session["glean_oauth_client_id"] = client_id
        request.session["glean_oauth_popup"] = popup
        
        # Build authorization URL
        from urllib.parse import urlencode
        params = {
            "response_type": "code",
            "client_id": client_id,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "redirect_uri": redirect_uri,
            "state": state
        }
        
        # Add resource parameter if MCP server URL is specified (Glean pattern)
        if app_config.mcp_glean_url:
            params["resource"] = app_config.mcp_glean_url
        
        auth_url = f"{oauth_config['authorization_endpoint']}?{urlencode(params)}"
        
        logger.info(f"🔐 Initiating Glean OAuth flow")
        logger.info(f"   Client ID: {client_id}")
        logger.info(f"   Popup: {popup}")
        logger.info(f"   Authorization endpoint: {oauth_config['authorization_endpoint']}")
        
        return RedirectResponse(url=auth_url)
        
    except Exception as e:
        logger.error(f"❌ Error initiating Glean OAuth login: {e}", exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate Glean login"
        )


@router.get("/callback")
async def glean_callback(
    request: Request,
    code: str = Query(..., description="Authorization code from Glean"),
    state: str = Query(..., description="State parameter for CSRF protection"),
    error: str = Query(None, description="Error from Glean OAuth")
):
    """
    Handle Glean OAuth callback
    
    Args:
        request: FastAPI request object
        code: Authorization code from Glean
        state: State parameter for CSRF protection
        error: Error parameter if OAuth failed
        
    Returns:
        Redirect to frontend with success/error status OR HTML popup response
    """
    try:
        # Get session data
        session_state = request.session.get("glean_oauth_state")
        code_verifier = request.session.get("glean_oauth_code_verifier")
        client_id = request.session.get("glean_oauth_client_id")
        is_popup = request.session.get("glean_oauth_popup", False)
        
        # Check for OAuth errors
        if error:
            logger.warning(f"⚠️ Glean OAuth error: {error}")
            # Clear session data
            request.session.pop("glean_oauth_state", None)
            request.session.pop("glean_oauth_code_verifier", None)
            request.session.pop("glean_oauth_client_id", None)
            request.session.pop("glean_oauth_popup", None)
            
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html(error))
            return RedirectResponse(
                url=f"{app_config.auth_login_redirect}?error={error}"
            )
        
        # Verify state parameter
        if not session_state or session_state != state:
            logger.warning("⚠️ Invalid state parameter in Glean OAuth callback")
            # Clear session data
            request.session.pop("glean_oauth_state", None)
            request.session.pop("glean_oauth_code_verifier", None)
            request.session.pop("glean_oauth_client_id", None)
            request.session.pop("glean_oauth_popup", None)
            
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("invalid_state"))
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="Invalid state parameter"
            )
        
        # Clear session data immediately
        request.session.pop("glean_oauth_state", None)
        request.session.pop("glean_oauth_popup", None)
        
        # Get session_id first (needed for OAuth config retrieval)
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        
        if not session_id:
            logger.error("❌ No session_id found - user must be logged in first")
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("not_logged_in"))
            return RedirectResponse(
                url=f"{app_config.auth_login_redirect}?error=not_logged_in"
            )
        
        # Get OAuth config from session
        import json
        
        oauth_config_str = oidc_auth_manager.session_store.get_session_token(
            session_id,
            "glean_oauth_config"
        )
        
        if not oauth_config_str:
            logger.error("❌ No OAuth config found in session")
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="OAuth configuration not found. Please restart the flow."
            )
        
        oauth_config = json.loads(oauth_config_str)
        
        # Exchange code for tokens using discovered token endpoint
        import httpx
        
        token_data_form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": app_config.glean_oauth_redirect_uri,
            "client_id": client_id,
            "code_verifier": code_verifier
        }
        
        logger.info(f"🔄 Exchanging authorization code for access token...")
        logger.info(f"   Token endpoint: {oauth_config['token_endpoint']}")
        logger.info(f"   Client ID: {client_id}")
        
        async with httpx.AsyncClient() as http_client:
            response = await http_client.post(
                oauth_config["token_endpoint"],
                data=token_data_form,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0
            )
            
            if response.status_code != 200:
                logger.error(f"❌ Token exchange failed: {response.status_code}")
                logger.error(f"Response: {response.text}")
                response.raise_for_status()
            
            token_data = response.json()
        
        # Clear code_verifier after use
        request.session.pop("glean_oauth_code_verifier", None)

        # Encrypt and store Glean token in Redis
        from app.utils.token_encryption_utils import cross_store_to_slack_session, store_encrypted_token
        store_encrypted_token(session_id, "glean_access_token", token_data["access_token"])
        cross_store_to_slack_session(session_id, "glean_access_token", token_data["access_token"])

        # Store token metadata
        if "expires_in" in token_data:
            request.session["glean_token_expires_in"] = token_data["expires_in"]

        logger.info(f"✅ Successfully authenticated Glean for session {session_id}")

        # Return appropriate response based on flow type
        if is_popup:
            # For popup, return success HTML that closes the window
            return HTMLResponse(content=_get_popup_success_html(code, state))
        else:
            # For regular flow, redirect to dashboard
            return RedirectResponse(url=f"{app_config.auth_login_redirect}?glean_auth=success")
        
    except Exception as e:
        logger.error(f"❌ Error in Glean OAuth callback: {e}", exc_info=True)
        
        # Clear all session data on error
        request.session.pop("glean_oauth_state", None)
        request.session.pop("glean_oauth_code_verifier", None)
        request.session.pop("glean_oauth_popup", None)
        
        is_popup = request.session.get("glean_oauth_popup", False)
        if is_popup:
            return HTMLResponse(content=_get_popup_error_html("oauth_callback_failed"))
        return RedirectResponse(
            url=f"{app_config.auth_login_redirect}?error=oauth_callback_failed"
        )


@router.post("/callback")
async def glean_callback_post(
    request: Request,
    callback_data: CallbackRequest
):
    """
    Handle Glean OAuth callback via POST request (for frontend JavaScript)
    
    Args:
        request: FastAPI request object
        callback_data: Authorization code and state from frontend
        
    Returns:
        JSON response with success/error status
    """
    try:
        # Verify state parameter
        session_state = request.session.get("glean_oauth_state")
        code_verifier = request.session.get("glean_oauth_code_verifier")
        client_id = request.session.get("glean_oauth_client_id")
        
        if not session_state or session_state != callback_data.state:
            logger.warning("⚠️ Invalid state parameter in Glean OAuth callback")
            # Clear session data on error
            request.session.pop("glean_oauth_state", None)
            request.session.pop("glean_oauth_code_verifier", None)
            request.session.pop("glean_oauth_popup", None)
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="Invalid state parameter"
            )
        
        # Get session ID first
        from app.routes.oidc import oidc_auth_manager
        import json
        
        session_id = request.cookies.get("auth-session")
        
        if not session_id:
            logger.error("❌ No session_id found - user must be logged in first")
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="User must be logged in first"
            )
        
        # Get OAuth config from session
        oauth_config_str = oidc_auth_manager.session_store.get_session_token(
            session_id,
            "glean_oauth_config"
        )
        
        if not oauth_config_str:
            logger.error("❌ No OAuth config found in session")
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="OAuth configuration not found. Please restart the flow."
            )
        
        oauth_config = json.loads(oauth_config_str)
        
        # Exchange code for tokens using discovered token endpoint
        import httpx
        
        token_data_form = {
            "grant_type": "authorization_code",
            "code": callback_data.code,
            "redirect_uri": app_config.glean_oauth_redirect_uri,
            "client_id": client_id,
            "code_verifier": code_verifier
        }
        
        logger.info(f"🔄 Exchanging authorization code for access token (POST callback)...")
        
        async with httpx.AsyncClient() as http_client:
            response = await http_client.post(
                oauth_config["token_endpoint"],
                data=token_data_form,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0
            )
            
            if response.status_code != 200:
                logger.error(f"❌ Token exchange failed: {response.status_code}")
                logger.error(f"Response: {response.text}")
                response.raise_for_status()
            
            token_data = response.json()
        
        # Clear OAuth session data
        request.session.pop("glean_oauth_state", None)
        request.session.pop("glean_oauth_popup", None)
        request.session.pop("glean_oauth_code_verifier", None)
        request.session.pop("glean_oauth_client_id", None)

        # Encrypt and store Glean token in Redis
        from app.utils.token_encryption_utils import cross_store_to_slack_session, store_encrypted_token
        store_encrypted_token(session_id, "glean_access_token", token_data["access_token"])
        cross_store_to_slack_session(session_id, "glean_access_token", token_data["access_token"])

        # Store token metadata
        if "expires_in" in token_data:
            request.session["glean_token_expires_in"] = token_data["expires_in"]

        logger.info(f"✅ Successfully authenticated Glean for session {session_id}")

        return JSONResponse(content={
            "success": True,
            "message": "Glean authentication successful"
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error in Glean OAuth POST callback: {e}", exc_info=True)
        
        # Clear all session data on error
        request.session.pop("glean_oauth_state", None)
        request.session.pop("glean_oauth_code_verifier", None)
        request.session.pop("glean_oauth_popup", None)
        
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OAuth callback failed"
        )


@router.get("/status")
async def glean_status(request: Request):
    """
    Check if user has authenticated with Glean
    
    Returns:
        JSON with connection status
    """
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        
        logger.info(f"🔍 Glean status check - session_id: {session_id[:10] if session_id else 'None'}...")
        logger.info(f"🔍 All cookies: {list(request.cookies.keys())}")
        
        if not session_id:
            logger.warning("⚠️ No auth-session cookie found in Glean status check")
            return JSONResponse(content={
                "connected": False,
                "reason": "not_logged_in"
            })
        
        # Check if Glean token exists in Redis
        glean_token = oidc_auth_manager.session_store.get_session_token(
            session_id,
            "glean_access_token"
        )
        
        if glean_token:
            return JSONResponse(content={
                "connected": True,
                "token_length": len(glean_token)
            })
        else:
            return JSONResponse(content={
                "connected": False,
                "reason": "no_token"
            })
            
    except Exception as e:
        logger.error(f"❌ Error checking Glean status: {e}", exc_info=True)
        return JSONResponse(content={
            "connected": False,
            "reason": "error"
        })


@router.post("/logout")
async def glean_logout(request: Request):
    """
    Logout from Glean (clear tokens)
    
    Returns:
        JSON response
    """
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        
        if session_id:
            # Clear Glean token from Redis (set to empty string)
            oidc_auth_manager.session_store.set_session_token(
                session_id,
                "glean_access_token",
                ""
            )
            logger.info(f"✅ Cleared Glean token for session {session_id}")
        
        # Clear session metadata
        request.session.pop("glean_token_expires_in", None)
        
        return JSONResponse(content={
            "success": True,
            "message": "Logged out from Glean"
        })
        
    except Exception as e:
        logger.error(f"❌ Error logging out from Glean: {e}", exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed"
        )

