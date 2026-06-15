"""
Slack MCP OAuth 2.0 Routes for Analytics Portal
Handles OAuth flow endpoints with confidential client (client_secret)
"""

import logging
import secrets

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_500_INTERNAL_SERVER_ERROR,
)

from app.core.config import app_config
from app.core.slack_mcp_oauth_service import slack_mcp_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/slack-mcp", tags=["Slack MCP OAuth"])


SLACK_SCOPES = " ".join([
    "channels:history",
    "channels:read",
    "channels:write",
    "chat:write",
    "files:read",
    "files:write",
    "groups:history",
    "groups:read",
    "groups:write",
    "links:read",
    "links:write",
    "mpim:history",
    "mpim:read",
    "mpim:write",
    "search:read.private",
    "search:read.public",
    "search:read.users",
    "users:read",
    "users:read.email",
])

def _get_popup_success_html(code: str, state: str) -> str:
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Slack Authentication Successful</title>
        <style>
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                margin: 0;
                background: linear-gradient(135deg, #4A154B 0%, #611f69 100%);
                color: white;
            }
            .container {
                text-align: center;
                padding: 2rem;
                background: rgba(255, 255, 255, 0.1);
                border-radius: 16px;
                backdrop-filter: blur(10px);
            }
            .checkmark {
                font-size: 64px;
                margin-bottom: 1rem;
                animation: scale-in 0.3s ease-out;
            }
            @keyframes scale-in {
                from { transform: scale(0); }
                to { transform: scale(1); }
            }
            h1 {
                margin: 0 0 0.5rem 0;
                font-size: 24px;
            }
            p {
                margin: 0;
                opacity: 0.9;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="checkmark">&#10003;</div>
            <h1>Authentication Successful</h1>
            <p>You can close this window</p>
        </div>
        <script>
            if (window.opener && !window.opener.closed) {
                console.log('[Slack OAuth] Sending success message to parent window');
                window.opener.postMessage(
                    { type: 'slack-oauth-success' },
                    window.location.origin
                );
            }
            setTimeout(() => {
                window.close();
            }, 2500);
        </script>
    </body>
    </html>
    """


def _get_popup_error_html(error: str) -> str:
    error_messages = {
        "access_denied": "You denied access to Slack",
        "invalid_state": "Security validation failed. Please try again.",
        "oauth_callback_failed": "Failed to complete authentication. Please try again.",
    }
    message = error_messages.get(error, f"Authentication error: {error}")

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Slack Authentication Failed</title>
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
            <div class="error-icon">&#10007;</div>
            <h1>Authentication Failed</h1>
            <p>{message}</p>
        </div>
        <script>
            if (window.opener) {{
                window.opener.postMessage(
                    {{
                        type: 'slack-oauth-error',
                        error: '{error}'
                    }},
                    window.location.origin
                );
            }}
            setTimeout(() => {{
                window.close();
            }}, 3000);
        </script>
    </body>
    </html>
    """


@router.get("/login")
async def slack_login(
    request: Request,
    popup: bool = Query(False, description="Whether this is a popup OAuth flow"),
):
    """
    Initiate Slack MCP OAuth login flow.

    Slack uses confidential client OAuth (client_id + client_secret).
    No PKCE or dynamic registration needed.
    """
    try:
        session_id = request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="User must be logged in first",
            )

        state = secrets.token_urlsafe(32)

        # Store OAuth data in session
        request.session["slack_mcp_oauth_state"] = state
        request.session["slack_mcp_oauth_popup"] = popup

        auth_url = slack_mcp_oauth_service.get_authorization_url(state, SLACK_SCOPES)

        logger.info(f"Initiating Slack OAuth flow (popup: {popup})")

        return RedirectResponse(url=auth_url)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error initiating Slack OAuth login: {e}", exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate Slack login",
        )


@router.get("/callback")
async def slack_callback(
    request: Request,
    code: str = Query(None, description="Authorization code from Slack"),
    state: str = Query(None, description="State parameter for CSRF protection"),
    error: str = Query(None, description="Error from Slack OAuth"),
):
    """Handle Slack OAuth callback."""
    try:
        session_state = request.session.get("slack_mcp_oauth_state")
        is_popup = request.session.get("slack_mcp_oauth_popup", False)

        # Check for OAuth errors
        if error:
            logger.warning(f"Slack OAuth error: {error}")
            request.session.pop("slack_mcp_oauth_state", None)
            request.session.pop("slack_mcp_oauth_popup", None)

            if is_popup:
                return HTMLResponse(content=_get_popup_error_html(error))
            return RedirectResponse(
                url=f"{app_config.auth_login_redirect}?error={error}"
            )

        # Verify state parameter
        if not session_state or session_state != state:
            logger.warning("Invalid state parameter in Slack OAuth callback")
            request.session.pop("slack_mcp_oauth_state", None)
            request.session.pop("slack_mcp_oauth_popup", None)

            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("invalid_state"))
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="Invalid state parameter",
            )

        # Clear session data
        request.session.pop("slack_mcp_oauth_state", None)
        request.session.pop("slack_mcp_oauth_popup", None)

        # Get session_id
        from app.routes.oidc import oidc_auth_manager

        session_id = request.cookies.get("auth-session")

        if not session_id:
            logger.error("No session_id found - user must be logged in first")
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("not_logged_in"))
            return RedirectResponse(
                url=f"{app_config.auth_login_redirect}?error=not_logged_in"
            )

        # Exchange code for tokens
        token_data = await slack_mcp_oauth_service.exchange_code_for_tokens(code)

        # Slack returns access_token at top level
        access_token = token_data["access_token"]

        # Encrypt and store Slack token in Redis
        from app.utils.token_encryption_utils import cross_store_to_slack_session, store_encrypted_token
        store_encrypted_token(session_id, "slack_access_token", access_token)
        cross_store_to_slack_session(session_id, "slack_access_token", access_token)

        logger.info(f"Successfully authenticated Slack for session {session_id}")

        # Clear agent cache to ensure fresh token is used
        from app.streaming.agent_config import AgentCacheManager

        AgentCacheManager.clear_cache()
        logger.info("Cleared agent cache after Slack OAuth refresh")

        if is_popup:
            return HTMLResponse(content=_get_popup_success_html(code, state))
        return RedirectResponse(
            url=f"{app_config.auth_login_redirect}?slack_auth=success"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in Slack OAuth callback: {e}", exc_info=True)

        request.session.pop("slack_mcp_oauth_state", None)
        request.session.pop("slack_mcp_oauth_popup", None)

        is_popup = request.session.get("slack_mcp_oauth_popup", False)
        if is_popup:
            return HTMLResponse(content=_get_popup_error_html("oauth_callback_failed"))
        return RedirectResponse(
            url=f"{app_config.auth_login_redirect}?error=oauth_callback_failed"
        )


@router.get("/status")
async def slack_status(request: Request):
    """Check if user has authenticated with Slack."""
    try:
        from app.routes.oidc import oidc_auth_manager

        session_id = request.cookies.get("auth-session")

        if not session_id:
            return JSONResponse(content={"connected": False, "reason": "not_logged_in"})

        slack_token = oidc_auth_manager.session_store.get_session_token(
            session_id,
            "slack_access_token",
        )

        if slack_token:
            return JSONResponse(content={
                "connected": True,
                "token_length": len(slack_token),
            })
        return JSONResponse(content={"connected": False, "reason": "no_token"})

    except Exception as e:
        logger.error(f"Error checking Slack status: {e}", exc_info=True)
        return JSONResponse(content={"connected": False, "reason": "error"})


@router.post("/logout")
async def slack_logout(request: Request):
    """Logout from Slack (clear tokens)."""
    try:
        from app.routes.oidc import oidc_auth_manager

        session_id = request.cookies.get("auth-session")

        if session_id:
            oidc_auth_manager.session_store.set_session_token(
                session_id,
                "slack_access_token",
                "",
            )
            logger.info(f"Cleared Slack token for session {session_id}")

        return JSONResponse(content={
            "success": True,
            "message": "Logged out from Slack",
        })

    except Exception as e:
        logger.error(f"Error logging out from Slack: {e}", exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed",
        )
