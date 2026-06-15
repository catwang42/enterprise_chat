"""
GitLab MCP OAuth 2.1 Routes for Analytics Portal
Handles the OAuth flow between analytics-portal and the mcp-gitlab server.

Flow:
  GET /auth/gitlab-mcp/login      → register client, build /authorize URL, redirect user
  GET /auth/gitlab-mcp/callback   → verify state, exchange MCP code, store token in Redis
  POST /auth/gitlab-mcp/callback  → same as above but for JavaScript popup flows
  GET /auth/gitlab-mcp/status     → check whether a GitLab MCP token exists in session
  POST /auth/gitlab-mcp/logout    → clear the token from Redis
"""

import logging
import secrets
import time

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from starlette.status import HTTP_400_BAD_REQUEST, HTTP_500_INTERNAL_SERVER_ERROR

from app.core.config import app_config
from app.core.gitlab_mcp_oauth_service import gitlab_mcp_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/gitlab-mcp", tags=["GitLab MCP OAuth"])


class CallbackRequest(BaseModel):
    code: str
    state: str


# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------

def _popup_success_html() -> str:
    return """<!DOCTYPE html>
<html>
<head>
  <title>GitLab Authentication Successful</title>
  <style>
    body {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      display: flex; justify-content: center; align-items: center;
      height: 100vh; margin: 0;
      background: linear-gradient(135deg, #FC6D26 0%, #E24329 100%);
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
    <h1>GitLab Authentication Successful</h1>
    <p>You can close this window</p>
  </div>
  <script>
    if (window.opener && !window.opener.closed) {
      window.opener.postMessage({ type: 'gitlab-mcp-oauth-success' }, window.location.origin);
    }
    setTimeout(() => window.close(), 2500);
  </script>
</body>
</html>"""


def _popup_error_html(error: str) -> str:
    messages = {
        "access_denied": "You denied access to GitLab.",
        "invalid_state": "Security validation failed. Please try again.",
        "oauth_callback_failed": "Failed to complete authentication. Please try again.",
        "not_logged_in": "You must be logged in to connect GitLab.",
    }
    message = messages.get(error, f"Authentication error: {error}")
    return f"""<!DOCTYPE html>
<html>
<head>
  <title>GitLab Authentication Failed</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      display: flex; justify-content: center; align-items: center;
      height: 100vh; margin: 0;
      background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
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
        {{ type: 'gitlab-mcp-oauth-error', error: '{error}' }},
        window.location.origin
      );
    }}
    setTimeout(() => window.close(), 3000);
  </script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Token storage helper
# ---------------------------------------------------------------------------

def _store_gitlab_mcp_tokens(session_id: str, client_id: str, token_data: dict) -> None:
    """Persist access token, refresh token, expiry and client_id to the session store."""
    from app.routes.oidc import oidc_auth_manager
    from app.utils.token_encryption_utils import cross_store_to_slack_session, store_encrypted_token

    store_encrypted_token(session_id, "gitlab_mcp_access_token", token_data["access_token"])
    cross_store_to_slack_session(session_id, "gitlab_mcp_access_token", token_data["access_token"])

    if token_data.get("refresh_token"):
        store_encrypted_token(session_id, "gitlab_mcp_refresh_token", token_data["refresh_token"])
        cross_store_to_slack_session(session_id, "gitlab_mcp_refresh_token", token_data["refresh_token"])

    expires_in = token_data.get("expires_in", 3600)
    expires_at = str(time.time() + expires_in)
    oidc_auth_manager.session_store.set_session_token(session_id, "gitlab_mcp_expires_at", expires_at)

    # client_id is needed for refresh requests (public PKCE client — not a secret)
    oidc_auth_manager.session_store.set_session_token(session_id, "gitlab_mcp_client_id", client_id)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/login")
async def gitlab_mcp_login(
    request: Request,
    popup: bool = Query(False, description="Whether this is a popup OAuth flow"),
) -> RedirectResponse:
    """
    Initiate the GitLab MCP OAuth 2.1 login flow.

    Registers a dynamic OAuth client with the mcp-gitlab server, generates a
    PKCE pair and CSRF state token, stores them in the Starlette session cookie,
    then redirects the user's browser to the mcp-gitlab /authorize endpoint.

    The mcp-gitlab server then drives the GitLab OIDC login and redirects back
    to /auth/gitlab-mcp/callback with an MCP authorization code.
    """
    session_id = request.cookies.get("auth-session")
    if not session_id:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST,
            detail="User must be logged in first",
        )

    try:
        client_id = await gitlab_mcp_oauth_service.dynamic_register_client()
        code_verifier, code_challenge = gitlab_mcp_oauth_service.generate_pkce_pair()
        state = secrets.token_urlsafe(32)

        request.session["gitlab_mcp_oauth_state"] = state
        request.session["gitlab_mcp_oauth_code_verifier"] = code_verifier
        request.session["gitlab_mcp_oauth_client_id"] = client_id
        request.session["gitlab_mcp_oauth_popup"] = popup

        auth_url = gitlab_mcp_oauth_service.get_authorization_url(
            state, code_challenge, client_id
        )

        logger.info("Initiating GitLab MCP OAuth flow (popup=%s)", popup)
        return RedirectResponse(url=auth_url)

    except Exception as exc:
        logger.error("Error initiating GitLab MCP OAuth login: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate GitLab MCP login",
        ) from exc


@router.get("/callback")
async def gitlab_mcp_callback(
    request: Request,
    code: str = Query(None, description="MCP authorization code"),
    state: str = Query(None, description="CSRF state parameter"),
    error: str = Query(None, description="OAuth error code, if any"),
):
    """
    Handle the redirect from mcp-gitlab after the user authenticates with GitLab.

    Verifies the CSRF state, exchanges the MCP authorization code for an MCP
    access token via POST /token on the mcp-gitlab server, and stores the token
    in the Redis session under the key `gitlab_mcp_access_token`.
    """
    is_popup = request.session.get("gitlab_mcp_oauth_popup", False)

    def _clear_session() -> None:
        for key in (
            "gitlab_mcp_oauth_state",
            "gitlab_mcp_oauth_code_verifier",
            "gitlab_mcp_oauth_client_id",
            "gitlab_mcp_oauth_popup",
        ):
            request.session.pop(key, None)

    # OAuth error from upstream
    if error:
        logger.warning("GitLab MCP OAuth error received: %s", error)
        _clear_session()
        if is_popup:
            return HTMLResponse(content=_popup_error_html(error))
        return RedirectResponse(
            url=f"{app_config.auth_login_redirect}?error={error}"
        )

    # Validate required params
    if not code or not state:
        _clear_session()
        if is_popup:
            return HTMLResponse(content=_popup_error_html("invalid_state"))
        raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="Missing code or state")

    # CSRF check
    session_state = request.session.get("gitlab_mcp_oauth_state")
    if not session_state or session_state != state:
        logger.warning("Invalid state parameter in GitLab MCP OAuth callback")
        _clear_session()
        if is_popup:
            return HTMLResponse(content=_popup_error_html("invalid_state"))
        raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail="Invalid state parameter")

    code_verifier = request.session.get("gitlab_mcp_oauth_code_verifier")
    client_id = request.session.get("gitlab_mcp_oauth_client_id")

    # Clear state/popup flags before token exchange
    request.session.pop("gitlab_mcp_oauth_state", None)
    request.session.pop("gitlab_mcp_oauth_popup", None)

    session_id = request.cookies.get("auth-session")
    if not session_id:
        logger.error("No auth-session cookie found during GitLab MCP callback")
        _clear_session()
        if is_popup:
            return HTMLResponse(content=_popup_error_html("not_logged_in"))
        return RedirectResponse(
            url=f"{app_config.auth_login_redirect}?error=not_logged_in"
        )

    try:
        token_data = await gitlab_mcp_oauth_service.exchange_code_for_tokens(
            code, code_verifier, client_id
        )
    except Exception as exc:
        logger.error("GitLab MCP token exchange failed: %s", exc, exc_info=True)
        _clear_session()
        if is_popup:
            return HTMLResponse(content=_popup_error_html("oauth_callback_failed"))
        return RedirectResponse(
            url=f"{app_config.auth_login_redirect}?error=oauth_callback_failed"
        )
    finally:
        request.session.pop("gitlab_mcp_oauth_code_verifier", None)
        request.session.pop("gitlab_mcp_oauth_client_id", None)

    _store_gitlab_mcp_tokens(session_id, client_id, token_data)

    logger.info("GitLab MCP tokens stored for session %s (expires_in=%ss)", session_id, token_data.get("expires_in", "?"))

    # Clear agent cache so the new token is picked up immediately
    try:
        from app.streaming.agent_config import AgentCacheManager
        AgentCacheManager.clear_cache()
        logger.info("Cleared agent cache after GitLab MCP OAuth")
    except Exception:
        pass

    if is_popup:
        return HTMLResponse(content=_popup_success_html())
    return RedirectResponse(url=f"{app_config.auth_login_redirect}?gitlab_mcp_auth=success")


@router.post("/callback")
async def gitlab_mcp_callback_post(
    request: Request,
    callback_data: CallbackRequest,
) -> JSONResponse:
    """
    Handle the GitLab MCP OAuth callback via POST (for JavaScript popup flows).

    The frontend can POST the code and state received in the popup redirect here
    instead of relying on the browser redirect to the GET callback.
    """
    session_state = request.session.get("gitlab_mcp_oauth_state")
    code_verifier = request.session.get("gitlab_mcp_oauth_code_verifier")
    client_id = request.session.get("gitlab_mcp_oauth_client_id")

    if not session_state or session_state != callback_data.state:
        logger.warning("Invalid state parameter in GitLab MCP OAuth POST callback")
        for key in (
            "gitlab_mcp_oauth_state",
            "gitlab_mcp_oauth_code_verifier",
            "gitlab_mcp_oauth_client_id",
            "gitlab_mcp_oauth_popup",
        ):
            request.session.pop(key, None)
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST, detail="Invalid state parameter"
        )

    session_id = request.cookies.get("auth-session")
    if not session_id:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST, detail="User must be logged in first"
        )

    try:
        token_data = await gitlab_mcp_oauth_service.exchange_code_for_tokens(
            callback_data.code, code_verifier, client_id
        )
    except Exception as exc:
        logger.error("GitLab MCP POST callback token exchange failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail="OAuth callback failed"
        ) from exc
    finally:
        for key in (
            "gitlab_mcp_oauth_state",
            "gitlab_mcp_oauth_code_verifier",
            "gitlab_mcp_oauth_client_id",
            "gitlab_mcp_oauth_popup",
        ):
            request.session.pop(key, None)

    _store_gitlab_mcp_tokens(session_id, client_id, token_data)

    logger.info("GitLab MCP tokens stored for session %s (POST callback, expires_in=%ss)", session_id, token_data.get("expires_in", "?"))

    try:
        from app.streaming.agent_config import AgentCacheManager
        AgentCacheManager.clear_cache()
    except Exception:
        pass

    return JSONResponse(content={"success": True, "message": "GitLab MCP authentication successful"})


@router.get("/status")
async def gitlab_mcp_status(request: Request) -> JSONResponse:
    """Check whether the current session has a valid (non-expired) GitLab MCP access token."""
    import time
    from app.routes.oidc import oidc_auth_manager

    session_id = request.cookies.get("auth-session")
    if not session_id:
        return JSONResponse(content={"connected": False, "reason": "not_logged_in"})

    try:
        token = oidc_auth_manager.session_store.get_session_token(
            session_id, "gitlab_mcp_access_token"
        )
        if not token:
            return JSONResponse(content={"connected": False, "reason": "no_token"})

        # Also check expiry so the status dot reflects actual usability
        expires_at_str = oidc_auth_manager.session_store.get_session_token(
            session_id, "gitlab_mcp_expires_at"
        )
        if expires_at_str:
            try:
                if time.time() >= float(expires_at_str):
                    return JSONResponse(content={"connected": False, "reason": "token_expired"})
            except ValueError:
                pass  # Malformed expiry — treat as connected and let the refresh logic handle it

        return JSONResponse(content={"connected": True, "token_length": len(token)})
    except Exception as exc:
        logger.error("Error checking GitLab MCP status: %s", exc, exc_info=True)
        return JSONResponse(content={"connected": False, "reason": "error"})


@router.post("/logout")
async def gitlab_mcp_logout(request: Request) -> JSONResponse:
    """Clear the GitLab MCP access token from the current session."""
    from app.routes.oidc import oidc_auth_manager

    session_id = request.cookies.get("auth-session")
    if session_id:
        for key in (
            "gitlab_mcp_access_token",
            "gitlab_mcp_refresh_token",
            "gitlab_mcp_expires_at",
            "gitlab_mcp_client_id",
        ):
            oidc_auth_manager.session_store.set_session_token(session_id, key, "")
        logger.info("Cleared all GitLab MCP session keys for session %s", session_id)

    try:
        from app.streaming.agent_config import AgentCacheManager
        AgentCacheManager.clear_cache()
    except Exception:
        pass

    return JSONResponse(content={"success": True, "message": "Logged out from GitLab MCP"})
