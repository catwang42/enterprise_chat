"""
Google OAuth 2.0 Routes for Analytics Portal
Handles OAuth flow endpoints and user authentication
"""

import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from starlette.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_500_INTERNAL_SERVER_ERROR,
)

from app.core.config import app_config
from app.core.google_oauth_service import google_oauth_service
from app.storage.google_tokens_repository import google_tokens_repository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/google", tags=["Google OAuth"])


class CallbackRequest(BaseModel):
    code: str
    state: str


def get_current_user_id(request: Request) -> str:
    """
    Extract user ID from session or authentication context.
    Supports both legacy session-based auth (analytics-portal) and OIDC auth (omniagent-web).
    """
    # First, try to get user_id from session (legacy analytics-portal)
    user_id = request.session.get("user_id")
    if user_id:
        return user_id

    # If not found, try OIDC session (omniagent-web)
    session_id = request.cookies.get("auth-session")
    if session_id:
        try:
            from app.routes.oidc import oidc_auth_manager
            username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
            if username:
                return username
        except Exception as e:
            logger.warning(f"Failed to retrieve user from OIDC session: {e}")

    raise HTTPException(
        status_code=HTTP_401_UNAUTHORIZED,
        detail="User not authenticated"
    )


def _get_popup_success_html(code: str, state: str) -> str:
    """
    Generate HTML page for popup authentication success that communicates with parent window
    """
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Authentication Successful</title>
        <style>
            body {{
                font-family: Arial, sans-serif;
                text-align: center;
                padding: 40px;
                background-color: #f5f5f5;
            }}
            .success {{
                color: #4CAF50;
                font-size: 18px;
                margin-bottom: 20px;
            }}
            .closing {{
                color: #666;
                font-size: 14px;
            }}
        </style>
    </head>
    <body>
        <div class="success">✓ Authentication successful!</div>
        <div class="closing">This window will close automatically...</div>
        
        <script>
            console.log('Popup: Setting up URL-based communication');
            
            // Use URL hash to communicate with parent window
            // This avoids COOP policy issues
            const authData = {{
                type: 'GOOGLE_AUTH_SUCCESS',
                code: '{code}',
                state: '{state}'
            }};
            
            // Store in localStorage for parent to read
            localStorage.setItem('google_auth_result', JSON.stringify(authData));
            console.log('Popup: Auth data stored in localStorage');
            
            // Also try postMessage as fallback
            if (window.opener) {{
                try {{
                    window.opener.postMessage(authData, window.location.origin);
                    console.log('Popup: PostMessage sent successfully');
                }} catch (e) {{
                    console.log('Popup: PostMessage failed:', e);
                }}
            }}
            
            // Close popup after ensuring data is stored
            setTimeout(() => {{
                console.log('Popup: Closing window');
                window.close();
            }}, 300);
        </script>
    </body>
    </html>
    """


def _get_popup_error_html(error: str) -> str:
    """
    Generate HTML page for popup authentication error that communicates with parent window
    """
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Authentication Error</title>
        <style>
            body {{
                font-family: Arial, sans-serif;
                text-align: center;
                padding: 40px;
                background-color: #f5f5f5;
            }}
            .error {{
                color: #f44336;
                font-size: 18px;
                margin-bottom: 20px;
            }}
            .closing {{
                color: #666;
                font-size: 14px;
            }}
        </style>
    </head>
    <body>
        <div class="error">✗ Authentication failed</div>
        <div class="closing">This window will close automatically...</div>
        
        <script>
            console.log('Popup: Setting up error communication');
            
            // Use localStorage to communicate error
            const errorData = {{
                type: 'GOOGLE_AUTH_ERROR',
                error: '{error}'
            }};
            
            // Store in localStorage for parent to read
            localStorage.setItem('google_auth_result', JSON.stringify(errorData));
            console.log('Popup: Error data stored in localStorage');
            
            // Also try postMessage as fallback
            if (window.opener) {{
                try {{
                    window.opener.postMessage(errorData, window.location.origin);
                    console.log('Popup: Error postMessage sent successfully');
                }} catch (e) {{
                    console.log('Popup: Error postMessage failed:', e);
                }}
            }}
            
            // Close popup after ensuring data is stored
            setTimeout(() => {{
                console.log('Popup: Closing error window');
                window.close();
            }}, 300);
        </script>
    </body>
    </html>
    """


@router.get("/login")
async def google_login(
    request: Request,
    return_to: str = Query("dashboard", description="Where to redirect after authentication"),
    popup: bool = Query(False, description="Whether this is a popup OAuth flow")
):
    """
    Initiate Google OAuth login flow
    
    Args:
        return_to: Where to redirect after successful authentication (dashboard, file_picker)
        popup: Whether this is a popup OAuth flow
    
    Returns:
        Redirect to Google OAuth authorization URL
    """
    try:
        import base64

        # Generate CSRF token
        csrf_token = secrets.token_urlsafe(32)

        # Generate PKCE pair for secure OAuth flow
        code_verifier, code_challenge = google_oauth_service.generate_pkce_pair()

        # Backend handles callback directly (omniagent-web is the only frontend)
        redirect_uri = google_oauth_service.redirect_uri

        # Get user_id from OIDC session and encode in state
        user_id_for_state = None
        try:
            user_id_for_state = get_current_user_id(request)
        except HTTPException:
            pass

        if user_id_for_state:
            encoded_user_id = base64.urlsafe_b64encode(user_id_for_state.encode()).decode()
            state = f"{csrf_token}:{encoded_user_id}:{'1' if popup else '0'}"
        else:
            state = f"{csrf_token}::{'1' if popup else '0'}"

        request.session["oauth_state"] = csrf_token
        request.session["oauth_return_to"] = return_to
        request.session["oauth_popup"] = popup
        request.session["oauth_redirect_uri"] = redirect_uri
        request.session["oauth_code_verifier"] = code_verifier  # Store code_verifier for callback

        auth_url = google_oauth_service.get_authorization_url(
            state=state,
            redirect_uri=redirect_uri,
            code_challenge=code_challenge
        )

        logger.info(f"Redirecting to Google OAuth with PKCE, popup: {popup}, return_to: {return_to}")
        return RedirectResponse(url=auth_url)

    except Exception as e:
        logger.error(f"Error initiating Google OAuth login: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate Google login"
        )


@router.get("/callback")
async def google_callback(
    request: Request,
    code: str = Query(..., description="Authorization code from Google"),
    state: str = Query(..., description="State parameter for CSRF protection"),
    error: str = Query(None, description="Error from Google OAuth")
):
    """
    Handle Google OAuth callback
    
    Args:
        request: FastAPI request object
        code: Authorization code from Google
        state: State parameter for CSRF protection
        error: Error parameter if OAuth failed
        
    Returns:
        Redirect to frontend with success/error status OR HTML popup response
    """
    import base64

    try:
        # Extract popup from state first (format: "csrf_token:encoded_user_id:popup" or "csrf_token::popup")
        state_parts = state.split(":") if state else []
        state_csrf_token = state_parts[0] if state_parts else state

        # Extract popup from state as fallback (in case session is lost)
        state_popup = None
        if len(state_parts) >= 3:
            state_popup = state_parts[2] == '1'

        # Get session data with state fallback for popup
        session_state = request.session.get("oauth_state")
        return_to = request.session.get("oauth_return_to", "dashboard")
        is_popup = request.session.get("oauth_popup", state_popup if state_popup is not None else False)
        oauth_redirect_uri = request.session.get("oauth_redirect_uri")

        # Check for OAuth errors
        if error:
            logger.warning(f"Google OAuth error: {error}")
            request.session.pop("oauth_state", None)
            request.session.pop("oauth_return_to", None)
            request.session.pop("oauth_popup", None)
            request.session.pop("oauth_redirect_uri", None)
            request.session.pop("oauth_code_verifier", None)

            if is_popup:
                return HTMLResponse(content=_get_popup_error_html(error))
            return RedirectResponse(
                url=f"{app_config.auth_login_redirect}?error={error}"
            )

        # Verify state parameter
        if not session_state or session_state != state_csrf_token:
            logger.warning(f"Invalid state parameter. Expected: {session_state}, Got: {state_csrf_token}")
            request.session.pop("oauth_state", None)
            request.session.pop("oauth_return_to", None)
            request.session.pop("oauth_popup", None)
            request.session.pop("oauth_redirect_uri", None)
            request.session.pop("oauth_code_verifier", None)

            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("invalid_state"))
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="Invalid state parameter"
            )

        # Extract user_id from state if encoded (omniagent-web flow)
        # State format: csrf_token:encoded_user_id:popup or csrf_token::popup
        oauth_user_id = None
        if len(state_parts) >= 2 and state_parts[1]:
            try:
                encoded_user_id = state_parts[1]
                oauth_user_id = base64.urlsafe_b64decode(encoded_user_id.encode()).decode()
                logger.info(f"Extracted user_id from state: {oauth_user_id}")
            except Exception as e:
                logger.warning(f"Failed to extract user_id from state: {e}")

        # Get code_verifier from session before clearing
        code_verifier = request.session.get("oauth_code_verifier")

        # Clear session data
        request.session.pop("oauth_state", None)
        request.session.pop("oauth_return_to", None)
        request.session.pop("oauth_popup", None)
        request.session.pop("oauth_redirect_uri", None)
        request.session.pop("oauth_code_verifier", None)

        # Exchange code for tokens with PKCE
        token_data = google_oauth_service.exchange_code_for_tokens(
            code,
            state_csrf_token,
            redirect_uri=oauth_redirect_uri,
            code_verifier=code_verifier
        )

        # Get user info from Google
        user_info = google_oauth_service.get_user_info(token_data["access_token"])

        # Determine user_id: use encoded one from state (omniagent-web) or Google email (analytics-portal)
        if oauth_user_id:
            user_id = oauth_user_id
        else:
            user_id = user_info.get("email", user_info.get("id"))

        # Store user info in session
        request.session["user_id"] = user_id
        request.session["user_email"] = user_info.get("email")
        request.session["user_name"] = user_info.get("name")

        # Store tokens in database
        success = google_tokens_repository.store_tokens(user_id, token_data)

        if not success:
            logger.error(f"Failed to store Google tokens for user {user_id}")
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("token_storage_failed"))
            return RedirectResponse(
                url=f"{app_config.auth_login_redirect}?error=token_storage_failed"
            )

        logger.info(f"Successfully authenticated user {user_id} with Google")

        # For popup flow (omniagent-web), return HTML that closes the popup
        if is_popup:
            return HTMLResponse(content="""
<!DOCTYPE html>
<html>
<head>
    <title>Authentication Successful</title>
    <style>
        body { font-family: Arial, sans-serif; text-align: center; padding: 40px; background-color: #f5f5f5; }
        .success { color: #4CAF50; font-size: 48px; margin-bottom: 20px; }
        .message { color: #333; font-size: 18px; }
    </style>
</head>
<body>
    <div class="success">✓</div>
    <div class="message">Authentication successful!</div>
    <div style="color: #666; font-size: 14px; margin-top: 10px;">This window will close automatically...</div>
    <script>
        setTimeout(() => { window.close(); }, 1000);
    </script>
</body>
</html>
            """)

        # For regular flow, redirect based on return_to parameter
        if return_to == "file_picker":
            return RedirectResponse(url=f"{app_config.auth_login_redirect}?google_auth=success&show_file_picker=true")
        return RedirectResponse(url=f"{app_config.auth_login_redirect}?google_auth=success")

    except Exception as e:
        logger.error(f"Error in Google OAuth callback: {e}")

        # Extract popup from state as fallback (in case session is lost)
        state_popup_fallback = None
        try:
            if state:
                state_parts_fallback = state.split(":")
                if len(state_parts_fallback) >= 3:
                    state_popup_fallback = state_parts_fallback[2] == '1'
        except Exception:
            pass

        is_popup = request.session.get("oauth_popup", state_popup_fallback if state_popup_fallback is not None else False)

        request.session.pop("oauth_state", None)
        request.session.pop("oauth_return_to", None)
        request.session.pop("oauth_popup", None)
        request.session.pop("oauth_redirect_uri", None)
        request.session.pop("oauth_code_verifier", None)

        if is_popup:
            return HTMLResponse(content=_get_popup_error_html("oauth_callback_failed"))
        return RedirectResponse(
            url=f"{app_config.auth_login_redirect}?error=oauth_callback_failed"
        )


@router.post("/callback")
async def google_callback_post(
    request: Request,
    callback_data: CallbackRequest
):
    """
    Handle Google OAuth callback via POST request (legacy endpoint).
    
    Note: omniagent-web uses the popup + polling flow with GET /callback.
    This POST endpoint is kept for backward compatibility.

    
    Args:
        request: FastAPI request object
        callback_data: Authorization code and state from frontend
        
    Returns:
        JSON response with success/error status
    """
    try:
        # Verify state parameter
        session_state = request.session.get("oauth_state")
        if not session_state or session_state != callback_data.state:
            logger.warning("Invalid state parameter in OAuth callback")
            # Clear session data on error
            request.session.pop("oauth_state", None)
            request.session.pop("oauth_return_to", None)
            request.session.pop("oauth_popup", None)
            request.session.pop("oauth_redirect_uri", None)
            request.session.pop("oauth_code_verifier", None)
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="Invalid state parameter"
            )

        # Get the redirect URI and code_verifier that were used for this OAuth flow
        oauth_redirect_uri = request.session.get("oauth_redirect_uri")
        code_verifier = request.session.get("oauth_code_verifier")

        # Clear all OAuth session data
        request.session.pop("oauth_state", None)
        request.session.pop("oauth_return_to", None)
        request.session.pop("oauth_popup", None)
        request.session.pop("oauth_redirect_uri", None)
        request.session.pop("oauth_code_verifier", None)

        # Exchange code for tokens using the correct redirect_uri and PKCE code_verifier
        token_data = google_oauth_service.exchange_code_for_tokens(
            callback_data.code,
            callback_data.state,
            redirect_uri=oauth_redirect_uri or google_oauth_service.redirect_uri,
            code_verifier=code_verifier
        )

        # Get user info from Google
        user_info = google_oauth_service.get_user_info(token_data["access_token"])

        # Store user info in session (replace with your user management logic)
        user_id = user_info.get("email", user_info.get("id"))
        request.session["user_id"] = user_id
        request.session["user_email"] = user_info.get("email")
        request.session["user_name"] = user_info.get("name")

        # Store tokens in database
        success = google_tokens_repository.store_tokens(user_id, token_data)

        if not success:
            logger.error(f"Failed to store Google tokens for user {user_id}")
            raise HTTPException(
                status_code=HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to store authentication tokens"
            )

        logger.info(f"Successfully authenticated user {user_id} with Google")

        return JSONResponse(
            content={
                "success": True,
                "message": "Successfully connected to Google Drive",
                "user": {
                    "email": user_info.get("email"),
                    "name": user_info.get("name")
                }
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in Google OAuth callback: {e}")
        # Clear session data on error
        request.session.pop("oauth_state", None)
        request.session.pop("oauth_return_to", None)
        request.session.pop("oauth_popup", None)
        request.session.pop("oauth_redirect_uri", None)
        request.session.pop("oauth_code_verifier", None)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OAuth callback failed"
        )


@router.get("/status")
async def google_auth_status(request: Request, user_id: str = Depends(get_current_user_id)):
    """
    Check Google authentication status for current user
    
    Returns:
        JSON response with authentication status
    """
    try:
        tokens = google_tokens_repository.get_tokens(user_id)

        if tokens:
            # Check if tokens are still valid (basic check)
            is_connected = tokens.access_token is not None

            return JSONResponse({
                "connected": is_connected,
                "user_email": request.session.get("user_email"),
                "scopes": tokens.scopes,
                "connected_at": tokens.created_at.isoformat() if tokens.created_at else None
            })
        return JSONResponse({
            "connected": False,
            "user_email": None,
            "scopes": [],
            "connected_at": None
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking Google auth status: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check authentication status"
        )


@router.post("/disconnect")
async def google_disconnect(request: Request, user_id: str = Depends(get_current_user_id)):
    """
    Disconnect Google account and revoke tokens
    
    Returns:
        JSON response with disconnection status
    """
    try:
        # Get current tokens
        tokens = google_tokens_repository.get_tokens(user_id)

        if tokens:
            # Revoke tokens with Google
            if tokens.access_token:
                google_oauth_service.revoke_token(tokens.access_token)

            if tokens.refresh_token:
                google_oauth_service.revoke_token(tokens.refresh_token)

            # Delete tokens from database
            google_tokens_repository.delete_tokens(user_id)

        # Clear Google-related session data
        request.session.pop("google_user_info", None)

        logger.info(f"Successfully disconnected Google account for user {user_id}")

        return JSONResponse({
            "success": True,
            "message": "Google account disconnected successfully"
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error disconnecting Google account: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to disconnect Google account"
        )


@router.get("/user-info")
async def get_google_user_info(request: Request, user_id: str = Depends(get_current_user_id)):
    """
    Get Google user information
    
    Returns:
        JSON response with user information from Google
    """
    try:
        tokens = google_tokens_repository.get_tokens(user_id)

        if not tokens or not tokens.access_token:
            raise HTTPException(
                status_code=HTTP_401_UNAUTHORIZED,
                detail="Google account not connected"
            )

        # Get fresh user info from Google
        user_info = google_oauth_service.get_user_info(tokens.access_token)

        return JSONResponse({
            "id": user_info.get("id"),
            "email": user_info.get("email"),
            "name": user_info.get("name"),
            "picture": user_info.get("picture"),
            "verified_email": user_info.get("verified_email")
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting Google user info: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user information"
        )
