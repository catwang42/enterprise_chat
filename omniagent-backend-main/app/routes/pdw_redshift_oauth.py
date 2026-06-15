"""
PDW Redshift OAuth 2.0 Routes (Authorization Code with PKCE)
"""

import logging

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from starlette.status import HTTP_400_BAD_REQUEST, HTTP_500_INTERNAL_SERVER_ERROR

from app.core.config import app_config
from app.core.pdw_redshift_oauth_service import pdw_redshift_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/pdw-redshift", tags=["PDW Redshift OAuth"])


class CallbackRequest(BaseModel):
    code: str
    state: str


def _popup_success_html() -> str:
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>PDW Redshift Authentication Successful</title>
        <style>
            body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%); color: white; }
            .container { text-align: center; padding: 2rem; background: rgba(255,255,255,0.1); border-radius: 16px; backdrop-filter: blur(10px); }
            .checkmark { font-size: 64px; margin-bottom: 1rem; }
            h1 { margin: 0 0 0.5rem 0; font-size: 24px; }
            p { margin: 0; opacity: 0.9; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="checkmark">✓</div>
            <h1>Authentication Successful</h1>
            <p>You can close this window</p>
        </div>
        <script>
            if (window.opener && !window.opener.closed) {
                window.opener.postMessage({ type: 'pdw-redshift-oauth-success' }, window.location.origin);
            }
            setTimeout(() => { window.close(); }, 2500);
        </script>
    </body>
    </html>
    """


def _popup_error_html(error: str) -> str:
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>PDW Redshift Authentication Failed</title>
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); color: white; }}
            .container {{ text-align: center; padding: 2rem; background: rgba(255,255,255,0.1); border-radius: 16px; backdrop-filter: blur(10px); }}
            .error-icon {{ font-size: 64px; margin-bottom: 1rem; }}
            h1 {{ margin: 0 0 0.5rem 0; font-size: 24px; }}
            p {{ margin: 0; opacity: 0.9; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="error-icon">✗</div>
            <h1>Authentication Failed</h1>
            <p>{error}</p>
        </div>
        <script>
            if (window.opener) {{
                window.opener.postMessage({{ type: 'pdw_redshift-oauth-error', error: '{error}' }}, window.location.origin);
            }}
            setTimeout(() => {{ window.close(); }}, 3000);
        </script>
    </body>
    </html>
    """


@router.get("/login")
async def pdw_redshift_login(
    request: Request,
    popup: bool = Query(False, description="Whether this is a popup OAuth flow"),
):
    """
    Initiate PDW Redshift OAuth with PKCE.
    """
    try:
        # Must be logged in (we rely on existing session cookie like Glean flow)
        session_id = request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="User must be logged in first")
        
        # Discover endpoints / resolve client
        from app.services.pdw_redshift_oauth_discovery import get_client_and_config
        client_id, oauth_config = await get_client_and_config(session_id, app_config.pdw_redshift_oauth_redirect_uri)
        
        # PKCE + state
        code_verifier, code_challenge = pdw_redshift_oauth_service.generate_pkce_pair()
        import secrets
        state = secrets.token_urlsafe(32)
        
        # Persist OAuth session context
        request.session["pdw_redshift_oauth_state"] = state
        request.session["pdw_redshift_oauth_code_verifier"] = code_verifier
        request.session["pdw_redshift_oauth_client_id"] = client_id
        request.session["pdw_redshift_oauth_popup"] = popup
        
        # Build auth URL (use discovered endpoint if available)
        authorize_url = oauth_config.get("authorization_endpoint")
        from urllib.parse import urlencode
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": app_config.pdw_redshift_oauth_redirect_uri,
            "scope": "user",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        auth_url = f"{authorize_url}?{urlencode(params)}"
        
        logger.info("🔐 Initiating PDW Redshift OAuth flow")
        logger.info(f"   Client ID: {client_id}")
        logger.info(f"   Popup: {popup}")
        logger.info(f"   Authorization endpoint: {authorize_url}")
        return RedirectResponse(url=auth_url)
    except Exception as e:
        logger.error(f"❌ Error initiating PDW Redshift OAuth login: {e}", exc_info=True)
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to initiate PDW Redshift login")


@router.get("/callback")
async def pdw_redshift_callback(
    request: Request,
    code: str = Query(..., description="Authorization code from PDW Redshift"),
    state: str = Query(..., description="CSRF state"),
    error: str | None = Query(None, description="OAuth error"),
):
    try:
        session_state = request.session.get("pdw_redshift_oauth_state")
        code_verifier = request.session.get("pdw_redshift_oauth_code_verifier")
        client_id = request.session.get("pdw_redshift_oauth_client_id")
        is_popup = request.session.get("pdw_redshift_oauth_popup", False)
        
        if error:
            logger.warning(f"⚠️ PDW Redshift OAuth error: {error}")
            # Clear session context
            for k in [
                "pdw_redshift_oauth_state",
                "pdw_redshift_oauth_code_verifier",
                "pdw_redshift_oauth_client_id",
                "pdw_redshift_oauth_popup",
            ]:
                request.session.pop(k, None)
            if is_popup:
                return HTMLResponse(content=_popup_error_html(error))
            return RedirectResponse(url=f"{app_config.auth_login_redirect}?error={error}")
        
        if not session_state or session_state != state:
            logger.warning("⚠️ Invalid PDW Redshift state parameter")
            for k in [
                "pdw_redshift_oauth_state",
                "pdw_redshift_oauth_code_verifier",
                "pdw_redshift_oauth_client_id",
                "pdw_redshift_oauth_popup",
            ]:
                request.session.pop(k, None)
            if is_popup:
                return HTMLResponse(content=_popup_error_html("invalid_state"))
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="Invalid state parameter")
        
        # Clear non-essential state immediately
        request.session.pop("pdw_redshift_oauth_state", None)
        request.session.pop("pdw_redshift_oauth_popup", None)
        
        # Get session_id to resolve discovered config
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        if not session_id:
            logger.error("❌ No session_id found - user must be logged in first")
            if is_popup:
                return HTMLResponse(content=_popup_error_html("not_logged_in"))
            return RedirectResponse(url=f"{app_config.auth_login_redirect}?error=not_logged_in")
        
        # Resolve OAuth config from cache
        import json
        oauth_config_str = oidc_auth_manager.session_store.get_session_token(session_id, "pdw_redshift_oauth_config")
        if not oauth_config_str:
            logger.error("❌ No PDW Redshift OAuth config found in session")
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="OAuth configuration not found. Please restart the flow.")
        oauth_config = json.loads(oauth_config_str)
        
        # Exchange code
        token_data = await pdw_redshift_oauth_service.exchange_code_for_tokens(
            code=code,
            code_verifier=code_verifier,
            client_id=client_id,
        )
        # Clear code verifier
        request.session.pop("pdw_redshift_oauth_code_verifier", None)
        
        # Store token in session-based redis
        oidc_auth_manager.session_store.set_session_token(
            session_id,
            "pdw_redshift_access_token",
            token_data["access_token"],
        )
        if "expires_in" in token_data:
            request.session["pdw_redshift_token_expires_in"] = token_data["expires_in"]
        
        logger.info(f"✅ Successfully authenticated PDW Redshift for session {session_id}")
        if is_popup:
            return HTMLResponse(content=_popup_success_html())
        return RedirectResponse(url=f"{app_config.auth_login_redirect}?pdw_redshift_auth=success")
    except Exception as e:
        logger.error(f"❌ Error in PDW Redshift OAuth callback: {e}", exc_info=True)
        # Clear session context
        for k in [
            "pdw_redshift_oauth_state",
            "pdw_redshift_oauth_code_verifier",
            "pdw_redshift_oauth_client_id",
            "pdw_redshift_oauth_popup",
        ]:
            request.session.pop(k, None)
        is_popup = request.session.get("pdw_redshift_oauth_popup", False)
        if is_popup:
            return HTMLResponse(content=_popup_error_html("oauth_callback_failed"))
        return RedirectResponse(url=f"{app_config.auth_login_redirect}?error=oauth_callback_failed")


@router.post("/callback")
async def pdw_redshift_callback_post(
    request: Request,
    callback_data: CallbackRequest,
):
    try:
        session_state = request.session.get("pdw_redshift_oauth_state")
        code_verifier = request.session.get("pdw_redshift_oauth_code_verifier")
        client_id = request.session.get("pdw_redshift_oauth_client_id")
        if not session_state or session_state != callback_data.state:
            for k in [
                "pdw_redshift_oauth_state",
                "pdw_redshift_oauth_code_verifier",
                "pdw_redshift_oauth_client_id",
                "pdw_redshift_oauth_popup",
            ]:
                request.session.pop(k, None)
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="Invalid state parameter")
        
        from app.routes.oidc import oidc_auth_manager
        import json
        session_id = request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="User must be logged in first")
        oauth_config_str = oidc_auth_manager.session_store.get_session_token(session_id, "pdw_redshift_oauth_config")
        if not oauth_config_str:
            raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="OAuth configuration not found. Please restart the flow.")
        oauth_config = json.loads(oauth_config_str)
        
        token_data = await pdw_redshift_oauth_service.exchange_code_for_tokens(
            code=callback_data.code,
            code_verifier=code_verifier,
            client_id=client_id,
        )
        
        # Clear OAuth session data
        for k in [
            "pdw_redshift_oauth_state",
            "pdw_redshift_oauth_popup",
            "pdw_redshift_oauth_code_verifier",
            "pdw_redshift_oauth_client_id",
        ]:
            request.session.pop(k, None)
        
        oidc_auth_manager.session_store.set_session_token(
            session_id,
            "pdw_redshift_access_token",
            token_data["access_token"],
        )
        if "expires_in" in token_data:
            request.session["pdw_redshift_token_expires_in"] = token_data["expires_in"]
        
        return JSONResponse(content={"success": True, "message": "PDW Redshift authentication successful"})
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error in PDW Redshift OAuth POST callback: {e}", exc_info=True)
        for k in [
            "pdw_redshift_oauth_state",
            "pdw_redshift_oauth_code_verifier",
            "pdw_redshift_oauth_popup",
        ]:
            request.session.pop(k, None)
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail="OAuth callback failed")


@router.get("/status")
async def pdw_redshift_status(request: Request):
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        if not session_id:
            return JSONResponse(content={"connected": False, "reason": "not_logged_in"})
        token = oidc_auth_manager.session_store.get_session_token(session_id, "pdw_redshift_access_token")
        if token:
            return JSONResponse(content={"connected": True, "token_length": len(token)})
        return JSONResponse(content={"connected": False, "reason": "no_token"})
    except Exception as e:
        logger.error(f"❌ Error checking PDW Redshift status: {e}", exc_info=True)
        return JSONResponse(content={"connected": False, "reason": "error"})


@router.post("/logout")
async def pdw_redshift_logout(request: Request):
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        if session_id:
            oidc_auth_manager.session_store.set_session_token(session_id, "pdw_redshift_access_token", "")
            logger.info(f"✅ Cleared PDW Redshift token for session {session_id}")
        request.session.pop("pdw_redshift_token_expires_in", None)
        return JSONResponse(content={"success": True, "message": "Logged out from PDW Redshift"})
    except Exception as e:
        logger.error(f"❌ Error logging out from PDW Redshift: {e}", exc_info=True)
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail="Logout failed")


