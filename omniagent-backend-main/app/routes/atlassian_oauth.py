"""
Atlassian Rovo MCP OAuth 2.0 Routes for Analytics Portal
Handles OAuth flow endpoints with PKCE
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
from app.core.atlassian_oauth_service import atlassian_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/atlassian", tags=["Atlassian OAuth"])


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
        <title>Atlassian Authentication Successful</title>
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                margin: 0;
                background: linear-gradient(135deg, #0052CC 0%, #2684FF 100%);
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
                console.log('[Atlassian OAuth] Sending success message to parent window');
                window.opener.postMessage(
                    {{ type: 'atlassian-oauth-success' }},
                    window.location.origin
                );
                console.log('[Atlassian OAuth] Success message sent');
            }} else {{
                console.error('[Atlassian OAuth] Parent window not available');
            }}
            // Auto-close after a longer delay to ensure message is received
            setTimeout(() => {{
                console.log('[Atlassian OAuth] Closing popup window');
                window.close();
            }}, 2500);
        </script>
    </body>
    </html>
    """


def _get_popup_error_html(error: str) -> str:
    """Generate HTML for OAuth popup error"""
    error_messages = {
        "access_denied": "You denied access to Atlassian",
        "invalid_state": "Security validation failed. Please try again.",
        "oauth_callback_failed": "Failed to complete authentication. Please try again."
    }
    message = error_messages.get(error, f"Authentication error: {error}")
    
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Atlassian Authentication Failed</title>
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
                        type: 'atlassian-oauth-error',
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
async def atlassian_login(
    request: Request,
    popup: bool = Query(False, description="Whether this is a popup OAuth flow")
):
    """
    Initiate Atlassian Rovo MCP OAuth login flow with PKCE
    
    This implementation follows:
    - RFC 7636: PKCE (Proof Key for Code Exchange)
    - RFC 7591: Dynamic Client Registration
    - Atlassian Rovo MCP OAuth 2.0 specifications
    
    Args:
        request: FastAPI request object
        popup: Whether this is a popup OAuth flow
        
    Returns:
        Redirect to Atlassian OAuth authorization URL
    """
    try:
        # Get session ID from auth-session cookie
        session_id = request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="User must be logged in first"
            )
        
        # Dynamically register OAuth client with Atlassian
        # This eliminates the need for manual client registration
        client_id = await atlassian_oauth_service.dynamic_register_client()
        
        # Generate PKCE pair
        code_verifier, code_challenge = atlassian_oauth_service.generate_pkce_pair()
        
        # Generate state parameter for CSRF protection
        import secrets
        state = secrets.token_urlsafe(32)
        
        # Store OAuth data in session
        request.session["atlassian_oauth_state"] = state
        request.session["atlassian_oauth_code_verifier"] = code_verifier
        request.session["atlassian_oauth_client_id"] = client_id
        request.session["atlassian_oauth_popup"] = popup
        
        # Get authorization URL
        auth_url = atlassian_oauth_service.get_authorization_url(state, code_challenge, client_id)
        
        logger.info(f"🔐 Initiating Atlassian OAuth flow")
        logger.info(f"   Client ID: {client_id}")
        logger.info(f"   Popup: {popup}")
        logger.info(f"   Redirect URI: {app_config.atlassian_oauth_redirect_uri}")
        
        return RedirectResponse(url=auth_url)
        
    except Exception as e:
        logger.error(f"❌ Error initiating Atlassian OAuth login: {e}", exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate Atlassian login"
        )


@router.get("/callback")
async def atlassian_callback(
    request: Request,
    code: str = Query(..., description="Authorization code from Atlassian"),
    state: str = Query(..., description="State parameter for CSRF protection"),
    error: str = Query(None, description="Error from Atlassian OAuth")
):
    """
    Handle Atlassian OAuth callback
    
    Args:
        request: FastAPI request object
        code: Authorization code from Atlassian
        state: State parameter for CSRF protection
        error: Error parameter if OAuth failed
        
    Returns:
        Redirect to frontend with success/error status OR HTML popup response
    """
    try:
        # Get session data
        session_state = request.session.get("atlassian_oauth_state")
        code_verifier = request.session.get("atlassian_oauth_code_verifier")
        client_id = request.session.get("atlassian_oauth_client_id")
        is_popup = request.session.get("atlassian_oauth_popup", False)
        
        # Check for OAuth errors
        if error:
            logger.warning(f"⚠️ Atlassian OAuth error: {error}")
            # Clear session data
            request.session.pop("atlassian_oauth_state", None)
            request.session.pop("atlassian_oauth_code_verifier", None)
            request.session.pop("atlassian_oauth_client_id", None)
            request.session.pop("atlassian_oauth_popup", None)
            
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html(error))
            return RedirectResponse(
                url=f"{app_config.auth_login_redirect}?error={error}"
            )
        
        # Verify state parameter
        if not session_state or session_state != state:
            logger.warning("⚠️ Invalid state parameter in Atlassian OAuth callback")
            # Clear session data
            request.session.pop("atlassian_oauth_state", None)
            request.session.pop("atlassian_oauth_code_verifier", None)
            request.session.pop("atlassian_oauth_client_id", None)
            request.session.pop("atlassian_oauth_popup", None)
            
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("invalid_state"))
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="Invalid state parameter"
            )
        
        # Clear session data immediately
        request.session.pop("atlassian_oauth_state", None)
        request.session.pop("atlassian_oauth_popup", None)
        
        # Get session_id
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        
        if not session_id:
            logger.error("❌ No session_id found - user must be logged in first")
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("not_logged_in"))
            return RedirectResponse(
                url=f"{app_config.auth_login_redirect}?error=not_logged_in"
            )
        
        # Exchange code for tokens
        token_data = await atlassian_oauth_service.exchange_code_for_tokens(
            code, 
            code_verifier, 
            client_id
        )
        
        # Clear code_verifier after use
        request.session.pop("atlassian_oauth_code_verifier", None)
        
        # Encrypt and store Atlassian token in Redis
        from app.utils.token_encryption_utils import cross_store_to_slack_session, store_encrypted_token
        store_encrypted_token(session_id, "atlassian_access_token", token_data["access_token"])
        cross_store_to_slack_session(session_id, "atlassian_access_token", token_data["access_token"])

        # Store token metadata
        if "expires_in" in token_data:
            request.session["atlassian_token_expires_in"] = token_data["expires_in"]

        logger.info(f"✅ Successfully authenticated Atlassian for session {session_id}")

        # Clear agent cache to ensure fresh token is used
        # This is necessary because cached agents have the old token baked in
        from app.streaming.agent_config import AgentCacheManager
        AgentCacheManager.clear_cache()
        logger.info("🔄 Cleared agent cache after Atlassian OAuth refresh")

        # Return appropriate response based on flow type
        if is_popup:
            # For popup, return success HTML that closes the window
            return HTMLResponse(content=_get_popup_success_html(code, state))
        else:
            # For regular flow, redirect to dashboard
            return RedirectResponse(url=f"{app_config.auth_login_redirect}?atlassian_auth=success")
        
    except Exception as e:
        logger.error(f"❌ Error in Atlassian OAuth callback: {e}", exc_info=True)
        
        # Clear all session data on error
        request.session.pop("atlassian_oauth_state", None)
        request.session.pop("atlassian_oauth_code_verifier", None)
        request.session.pop("atlassian_oauth_popup", None)
        
        is_popup = request.session.get("atlassian_oauth_popup", False)
        if is_popup:
            return HTMLResponse(content=_get_popup_error_html("oauth_callback_failed"))
        return RedirectResponse(
            url=f"{app_config.auth_login_redirect}?error=oauth_callback_failed"
        )


@router.post("/callback")
async def atlassian_callback_post(
    request: Request,
    callback_data: CallbackRequest
):
    """
    Handle Atlassian OAuth callback via POST request (for frontend JavaScript)
    
    Args:
        request: FastAPI request object
        callback_data: Authorization code and state from frontend
        
    Returns:
        JSON response with success/error status
    """
    try:
        # Verify state parameter
        session_state = request.session.get("atlassian_oauth_state")
        code_verifier = request.session.get("atlassian_oauth_code_verifier")
        client_id = request.session.get("atlassian_oauth_client_id")
        
        if not session_state or session_state != callback_data.state:
            logger.warning("⚠️ Invalid state parameter in Atlassian OAuth callback")
            # Clear session data on error
            request.session.pop("atlassian_oauth_state", None)
            request.session.pop("atlassian_oauth_code_verifier", None)
            request.session.pop("atlassian_oauth_popup", None)
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="Invalid state parameter"
            )
        
        # Get session ID
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        
        if not session_id:
            logger.error("❌ No session_id found - user must be logged in first")
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="User must be logged in first"
            )
        
        # Exchange code for tokens
        token_data = await atlassian_oauth_service.exchange_code_for_tokens(
            callback_data.code,
            code_verifier,
            client_id
        )
        
        # Clear OAuth session data
        request.session.pop("atlassian_oauth_state", None)
        request.session.pop("atlassian_oauth_popup", None)
        request.session.pop("atlassian_oauth_code_verifier", None)
        request.session.pop("atlassian_oauth_client_id", None)
        
        # Encrypt and store Atlassian token in Redis
        from app.utils.token_encryption_utils import cross_store_to_slack_session, store_encrypted_token
        store_encrypted_token(session_id, "atlassian_access_token", token_data["access_token"])
        cross_store_to_slack_session(session_id, "atlassian_access_token", token_data["access_token"])

        # Store token metadata
        if "expires_in" in token_data:
            request.session["atlassian_token_expires_in"] = token_data["expires_in"]

        logger.info(f"✅ Successfully authenticated Atlassian for session {session_id}")

        # Clear agent cache to ensure fresh token is used
        # This is necessary because cached agents have the old token baked in
        from app.streaming.agent_config import AgentCacheManager
        AgentCacheManager.clear_cache()
        logger.info("🔄 Cleared agent cache after Atlassian OAuth refresh")

        return JSONResponse(content={
            "success": True,
            "message": "Atlassian authentication successful"
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error in Atlassian OAuth POST callback: {e}", exc_info=True)
        
        # Clear all session data on error
        request.session.pop("atlassian_oauth_state", None)
        request.session.pop("atlassian_oauth_code_verifier", None)
        request.session.pop("atlassian_oauth_popup", None)
        
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OAuth callback failed"
        )


@router.get("/status")
async def atlassian_status(request: Request):
    """
    Check if user has authenticated with Atlassian
    
    Returns:
        JSON with connection status
    """
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        
        logger.info(f"🔍 Atlassian status check - session_id: {session_id[:10] if session_id else 'None'}...")
        
        if not session_id:
            logger.warning("⚠️ No auth-session cookie found in Atlassian status check")
            return JSONResponse(content={
                "connected": False,
                "reason": "not_logged_in"
            })
        
        # Check if Atlassian token exists in Redis
        atlassian_token = oidc_auth_manager.session_store.get_session_token(
            session_id,
            "atlassian_access_token"
        )
        
        if atlassian_token:
            return JSONResponse(content={
                "connected": True,
                "token_length": len(atlassian_token)
            })
        else:
            return JSONResponse(content={
                "connected": False,
                "reason": "no_token"
            })
            
    except Exception as e:
        logger.error(f"❌ Error checking Atlassian status: {e}", exc_info=True)
        return JSONResponse(content={
            "connected": False,
            "reason": "error"
        })


@router.post("/logout")
async def atlassian_logout(request: Request):
    """
    Logout from Atlassian (clear tokens)
    
    Returns:
        JSON response
    """
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        
        if session_id:
            # Clear Atlassian token from Redis (set to empty string)
            oidc_auth_manager.session_store.set_session_token(
                session_id,
                "atlassian_access_token",
                ""
            )
            logger.info(f"✅ Cleared Atlassian token for session {session_id}")
        
        # Clear session metadata
        request.session.pop("atlassian_token_expires_in", None)
        
        return JSONResponse(content={
            "success": True,
            "message": "Logged out from Atlassian"
        })
        
    except Exception as e:
        logger.error(f"❌ Error logging out from Atlassian: {e}", exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed"
        )
