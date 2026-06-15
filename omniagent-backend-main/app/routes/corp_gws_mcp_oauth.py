"""
Google Workspace MCP (corp-gws-mcp) OAuth 2.1 Routes for Analytics Portal
Handles MCP OAuth 2.1 PKCE flow for corp-gws-mcp (JumpCloud SSO).
Mirrors gitlab_mcp_oauth.py — corp-gws-mcp handles Google OAuth internally.

# TODO: extract to BaseMCPOAuthRouter when refactoring shared OAuth structure
"""

import logging
import secrets
import time

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from starlette.status import HTTP_400_BAD_REQUEST, HTTP_500_INTERNAL_SERVER_ERROR

from app.core.config import app_config
from app.core.corp_gws_mcp_oauth_service import corp_gws_mcp_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/corp-gws-mcp", tags=["Corp GWS MCP OAuth"])

_SESSION_KEYS = (
    "gws_mcp_oauth_state",
    "gws_mcp_code_verifier",
    "gws_mcp_client_id",
    "gws_mcp_redirect_uri",
    "gws_mcp_oauth_popup",
)


class CallbackRequest(BaseModel):
    code: str
    state: str


def _store_gws_mcp_tokens(session_id: str, token_data: dict, client_id: str) -> None:
    """Store all GWS MCP tokens: access + refresh + expiry + client_id. Always call after exchange."""
    from app.utils.token_encryption_utils import cross_store_to_slack_session, store_encrypted_token
    from app.streaming.agent_config import AgentCacheManager
    from app.routes.oidc import oidc_auth_manager

    access_token = token_data["access_token"]
    refresh_token = token_data.get("refresh_token")
    expires_in = token_data.get("expires_in", 3600)

    store_encrypted_token(session_id, "gws_access_token", access_token)
    if refresh_token:
        store_encrypted_token(session_id, "gws_refresh_token", refresh_token)
    oidc_auth_manager.session_store.set_session_token(
        session_id, "gws_expires_at", str(time.time() + expires_in - 60)
    )
    oidc_auth_manager.session_store.set_session_token(session_id, "gws_client_id", client_id)
    cross_store_to_slack_session(session_id, "gws_access_token", access_token)  # REQUIRED — all integrations
    AgentCacheManager.clear_cache()


def _clear_session_keys(session: dict) -> None:
    for key in _SESSION_KEYS:
        session.pop(key, None)


def _get_popup_success_html() -> str:
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Google Workspace Connected</title>
        <style>
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                display: flex; justify-content: center; align-items: center;
                height: 100vh; margin: 0;
                background: linear-gradient(135deg, #4285F4 0%, #34A853 100%);
                color: white;
            }
            .container {
                text-align: center; padding: 2rem;
                background: rgba(255,255,255,0.1);
                border-radius: 16px; backdrop-filter: blur(10px);
            }
            .checkmark { font-size: 64px; margin-bottom: 1rem; }
            h1 { margin: 0 0 0.5rem 0; font-size: 24px; }
            p { margin: 0; opacity: 0.9; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="checkmark">&#10003;</div>
            <h1>Google Workspace Connected</h1>
            <p>You can close this window</p>
        </div>
        <script>
            if (window.opener && !window.opener.closed) {
                window.opener.postMessage(
                    { type: 'corp-gws-mcp-oauth-success' },
                    window.location.origin
                );
            }
            setTimeout(() => { window.close(); }, 2500);
        </script>
    </body>
    </html>
    """


def _get_popup_error_html(error: str) -> str:
    messages = {
        "access_denied": "You denied access to Google Workspace.",
        "invalid_state": "Security validation failed. Please try again.",
        "oauth_callback_failed": "Failed to complete authentication. Please try again.",
        "not_logged_in": "You must be logged into the portal first.",
    }
    message = messages.get(error, f"Authentication error: {error}")
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Google Workspace Authentication Failed</title>
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                display: flex; justify-content: center; align-items: center;
                height: 100vh; margin: 0;
                background: linear-gradient(135deg, #EA4335 0%, #FBBC05 100%);
                color: white;
            }}
            .container {{
                text-align: center; padding: 2rem;
                background: rgba(255,255,255,0.1);
                border-radius: 16px; backdrop-filter: blur(10px);
            }}
            .error-icon {{ font-size: 64px; margin-bottom: 1rem; }}
            h1 {{ margin: 0 0 0.5rem 0; font-size: 24px; }}
            p {{ margin: 0; opacity: 0.9; }}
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
                    {{ type: 'corp-gws-mcp-oauth-error', error: '{error}' }},
                    window.location.origin
                );
            }}
            setTimeout(() => {{ window.close(); }}, 3000);
        </script>
    </body>
    </html>
    """


@router.get("/login")
async def gws_login(
    request: Request,
    popup: bool = Query(False, description="Whether this is a popup OAuth flow"),
):
    """Initiate corp-gws-mcp OAuth 2.1 login flow (PKCE + dynamic client registration)."""
    try:
        session_id = request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="User must be logged in first")

        base_url = str(request.base_url).rstrip("/")
        redirect_uri = f"{base_url}/auth/corp-gws-mcp/callback"

        reg = await corp_gws_mcp_oauth_service.dynamic_register_client(redirect_uri)
        client_id = reg["client_id"]

        code_verifier, code_challenge = corp_gws_mcp_oauth_service.generate_pkce_pair()
        state = secrets.token_urlsafe(32)

        request.session["gws_mcp_oauth_state"] = state
        request.session["gws_mcp_code_verifier"] = code_verifier
        request.session["gws_mcp_client_id"] = client_id
        request.session["gws_mcp_redirect_uri"] = redirect_uri
        request.session["gws_mcp_oauth_popup"] = popup

        auth_url = await corp_gws_mcp_oauth_service.get_authorization_url(
            client_id, redirect_uri, state, code_challenge
        )
        logger.info("Initiating corp-gws-mcp OAuth flow (popup: %s)", popup)
        return RedirectResponse(url=auth_url)

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error initiating GWS MCP OAuth login: %s", e, exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate Google Workspace login",
        )


@router.get("/callback")
async def gws_callback(
    request: Request,
    code: str = Query(None),
    state: str = Query(None),
    error: str = Query(None),
):
    """Handle corp-gws-mcp OAuth callback (browser redirect)."""
    is_popup = request.session.get("gws_mcp_oauth_popup", False)
    try:
        session_state = request.session.get("gws_mcp_oauth_state")

        if error:
            logger.warning("corp-gws-mcp OAuth error: %s", error)
            _clear_session_keys(request.session)
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html(error))
            return RedirectResponse(url=f"{app_config.auth_login_redirect}?error={error}")

        if not session_state or session_state != state:
            logger.warning("Invalid state parameter in corp-gws-mcp OAuth callback")
            _clear_session_keys(request.session)
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("invalid_state"))
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="Invalid state parameter")

        session_id = request.cookies.get("auth-session")
        if not session_id:
            _clear_session_keys(request.session)
            if is_popup:
                return HTMLResponse(content=_get_popup_error_html("not_logged_in"))
            return RedirectResponse(url=f"{app_config.auth_login_redirect}?error=not_logged_in")

        code_verifier = request.session.get("gws_mcp_code_verifier")
        client_id = request.session.get("gws_mcp_client_id")
        redirect_uri = request.session.get("gws_mcp_redirect_uri")
        _clear_session_keys(request.session)

        token_data = await corp_gws_mcp_oauth_service.exchange_code_for_tokens(
            code, client_id, redirect_uri, code_verifier
        )
        _store_gws_mcp_tokens(session_id, token_data, client_id)

        logger.info("Successfully authenticated corp-gws-mcp for session %s", session_id)
        if is_popup:
            return HTMLResponse(content=_get_popup_success_html())
        return RedirectResponse(url=f"{app_config.auth_login_redirect}?gws_auth=success")

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error in corp-gws-mcp OAuth callback: %s", e, exc_info=True)
        _clear_session_keys(request.session)
        if is_popup:
            return HTMLResponse(content=_get_popup_error_html("oauth_callback_failed"))
        return RedirectResponse(url=f"{app_config.auth_login_redirect}?error=oauth_callback_failed")


@router.post("/callback")
async def gws_callback_post(request: Request, callback_data: CallbackRequest):
    """Handle corp-gws-mcp OAuth callback via POST (JavaScript popup flows)."""
    try:
        session_state = request.session.get("gws_mcp_oauth_state")
        if not session_state or session_state != callback_data.state:
            logger.warning("Invalid state in corp-gws-mcp OAuth POST callback")
            _clear_session_keys(request.session)
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="Invalid state parameter")

        session_id = request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="User must be logged in first")

        code_verifier = request.session.get("gws_mcp_code_verifier")
        client_id = request.session.get("gws_mcp_client_id")
        redirect_uri = request.session.get("gws_mcp_redirect_uri")
        _clear_session_keys(request.session)

        token_data = await corp_gws_mcp_oauth_service.exchange_code_for_tokens(
            callback_data.code, client_id, redirect_uri, code_verifier
        )
        _store_gws_mcp_tokens(session_id, token_data, client_id)

        logger.info("Successfully authenticated corp-gws-mcp for session %s (POST callback)", session_id)
        return JSONResponse(content={"success": True, "message": "Google Workspace authentication successful"})

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error in corp-gws-mcp OAuth POST callback: %s", e, exc_info=True)
        _clear_session_keys(request.session)
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail="OAuth callback failed")


@router.get("/status")
async def gws_status(request: Request):
    """Check if user has an active corp-gws-mcp token."""
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        if not session_id:
            return JSONResponse(content={"connected": False, "reason": "not_logged_in"})

        gws_token = oidc_auth_manager.session_store.get_session_token(session_id, "gws_access_token")
        if gws_token:
            expires_at = oidc_auth_manager.session_store.get_session_token(session_id, "gws_expires_at")
            return JSONResponse(content={"connected": True, "token_length": len(gws_token), "expires_at": expires_at})
        return JSONResponse(content={"connected": False, "reason": "no_token"})

    except Exception as e:
        logger.error("Error checking corp-gws-mcp status: %s", e, exc_info=True)
        return JSONResponse(content={"connected": False, "reason": "error"})


@router.post("/logout")
async def gws_logout(request: Request):
    """Logout from corp-gws-mcp (clear all tokens)."""
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        if session_id:
            for key in ("gws_access_token", "gws_refresh_token", "gws_expires_at", "gws_client_id"):
                oidc_auth_manager.session_store.set_session_token(session_id, key, "")
            logger.info("Cleared corp-gws-mcp tokens for session %s", session_id)

        return JSONResponse(content={"success": True, "message": "Logged out from Google Workspace"})

    except Exception as e:
        logger.error("Error logging out from corp-gws-mcp: %s", e, exc_info=True)
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail="Logout failed")
