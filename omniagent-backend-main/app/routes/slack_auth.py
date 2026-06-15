"""
Slack Account Linking Routes

Handles the OAuth-style flow that links a Slack User ID to an OIDC session,
allowing the Slack bot to make authenticated requests on behalf of the user.

Flow:
1. Bot generates a signed, time-limited token for the Slack user:
       generate_slack_link_token(slack_user_id)  →  opaque token
2. Bot sends:  GET /auth/slack/link?token=<signed-token>
3. Backend verifies the HMAC signature and 15-minute expiry, extracts slack_user_id.
4. If user already has an auth-session cookie the mapping is saved immediately.
   Otherwise the user is redirected to OIDC login; slack_user_id is preserved
   via redirectTo=/auth/slack/callback?slack_user_id=<id>.
5. Backend stores   slack:{slack_user_id} -> oidc_session_id  in the session store.
6. A success page is shown; subsequent bot messages use the stored session.
7. If there is a pending question saved before linking, the bot answers it automatically.

Security:
- The token is HMAC-SHA256 signed with SLACK_SIGNING_SECRET and includes a
  timestamp, preventing an attacker from crafting a link for an arbitrary
  Slack user ID even if they know the target's Slack user ID.
- Tokens expire after 15 minutes.
"""

import base64
import hashlib
import hmac
import json
import logging
import time
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.core.config import app_config

logger = logging.getLogger(__name__)

slack_auth_router = APIRouter(prefix="/auth/slack", tags=["Slack Account Linking"])

# The mapping is stored inside the OIDC session store (works in all environments).
# We use a synthetic session ID "slack:{slack_user_id}" and store the OIDC session
# ID under the token key "oidc_session_id".
_SLACK_SESSION_PREFIX = "slack:"
_MAPPING_TOKEN_KEY = "oidc_session_id"
# TTL for the mapping: 7 days (in seconds)
_MAPPING_TTL_SECONDS = 7 * 24 * 3600

# OAuth token keys that should be carried over from an old session to a new one
# when the Slack→OIDC mapping is updated (e.g. after re-login).
_OAUTH_TOKEN_KEYS = [
    "glean_access_token",
    "atlassian_access_token",
    "gitlab_mcp_access_token",
    "gitlab_mcp_refresh_token",
    "slack_access_token",
]


# Linking tokens expire after 15 minutes
_LINK_TOKEN_TTL_SECONDS = 15 * 60
_LINK_TOKEN_SEPARATOR = ":"

# Pending question storage: keyed by slack_user_id, TTL matches link token TTL
_PENDING_QUESTION_PREFIX = "pending_slack_question:"
_PENDING_QUESTION_TTL_SECONDS = _LINK_TOKEN_TTL_SECONDS  # 15 minutes


# ---------------------------------------------------------------------------
# Signed token helpers  (anti-impersonation)
# ---------------------------------------------------------------------------

def generate_slack_link_token(slack_user_id: str) -> str:
    """Return a signed, time-limited token encoding *slack_user_id*.

    Format:  <slack_user_id>:<timestamp>:<hmac>
    The token is safe to include in a URL query parameter.
    """
    ts = str(int(time.time()))
    secret = (app_config.slack_signing_secret or app_config.session_secret_key).encode()
    payload = f"{slack_user_id}{_LINK_TOKEN_SEPARATOR}{ts}"
    sig = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()
    return f"{slack_user_id}{_LINK_TOKEN_SEPARATOR}{ts}{_LINK_TOKEN_SEPARATOR}{sig}"


def verify_slack_link_token(token: str) -> Optional[str]:
    """Verify *token* and return the embedded slack_user_id, or None if invalid/expired."""
    try:
        parts = token.split(_LINK_TOKEN_SEPARATOR, 2)
        if len(parts) != 3:
            return None
        slack_user_id, ts_str, provided_sig = parts
        # Check expiry
        if int(time.time()) - int(ts_str) > _LINK_TOKEN_TTL_SECONDS:
            logger.warning("Slack link token expired for user %s", slack_user_id)
            return None
        # Verify HMAC
        secret = (app_config.slack_signing_secret or app_config.session_secret_key).encode()
        payload = f"{slack_user_id}{_LINK_TOKEN_SEPARATOR}{ts_str}"
        expected_sig = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_sig, provided_sig):
            logger.warning("Slack link token HMAC mismatch for user %s", slack_user_id)
            return None
        return slack_user_id
    except Exception as exc:
        logger.warning("Error verifying Slack link token: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _session_store():
    """Return the OIDC session store (works in dev, stg, and prd)."""
    from app.routes.oidc import oidc_auth_manager
    return oidc_auth_manager.session_store


def _log_redis_key(label: str, synthetic_session: str) -> None:
    """Log the Redis hash key that would be generated for *synthetic_session*."""
    try:
        secret = _session_store().session_secret_key
        digest = hashlib.sha256(
            synthetic_session.encode("utf-8") + secret.encode("utf-8")
        ).digest()
        redis_key = base64.b64encode(digest).decode("utf-8")
        logger.info("[slack_auth] %s — synthetic_session=%r  redis_key=%s", label, synthetic_session, redis_key)
    except Exception as exc:
        logger.info("[slack_auth] %s — could not compute redis key: %s", label, exc)


def get_slack_user_id_for_username(username: str) -> Optional[str]:
    """Return the Slack user ID linked to *username*, or None."""
    if not username:
        return None
    try:
        synthetic = f"username_slack:{username}"
        return _session_store().get_session_token(synthetic, "slack_user_id") or None
    except Exception as exc:
        logger.warning("Error reading username→Slack mapping for %s: %s", username, exc)
        return None


def get_oidc_session_for_slack_user(slack_user_id: str) -> Optional[str]:
    """Return the OIDC session ID linked to *slack_user_id*, or None."""
    if not slack_user_id:
        return None

    try:
        synthetic_session = f"{_SLACK_SESSION_PREFIX}{slack_user_id}"
        _log_redis_key("get_oidc_session_for_slack_user", synthetic_session)
        value = _session_store().get_session_token(synthetic_session, _MAPPING_TOKEN_KEY)
        return value or None
    except Exception as exc:
        logger.warning("Error reading Slack mapping for %s: %s", slack_user_id, exc)
        return None


def save_oidc_session_for_slack_user(slack_user_id: str, oidc_session_id: str) -> bool:
    """Persist *slack_user_id* → *oidc_session_id* in the session store for 7 days."""
    if not slack_user_id or not oidc_session_id:
        return False

    try:
        import time
        synthetic_session = f"{_SLACK_SESSION_PREFIX}{slack_user_id}"
        store = _session_store()
        _log_redis_key("save_oidc_session_for_slack_user", synthetic_session)

        # Read old session before overwriting so we can migrate tokens
        old_session_id = store.get_session_token(synthetic_session, _MAPPING_TOKEN_KEY)

        store.set_session_token(synthetic_session, _MAPPING_TOKEN_KEY, oidc_session_id)
        # Set a 7-day expiry so stale mappings are cleaned up automatically
        store.set_expiry(synthetic_session, int(time.time()) + _MAPPING_TTL_SECONDS)
        # Also store the Slack user ID on the OIDC session for reverse lookup (unlink)
        store.set_session_token(oidc_session_id, "slack_user_id", slack_user_id)
        # Write username → slack_user_id reverse mapping so re-login can re-propagate the link
        username = store.get_session_token(oidc_session_id, "username")
        if username:
            username_synthetic = f"username_slack:{username}"
            store.set_session_token(username_synthetic, "slack_user_id", slack_user_id)
            store.set_expiry(username_synthetic, int(time.time()) + _MAPPING_TTL_SECONDS)

        # Migrate existing OAuth tokens from the old session to the new one so the
        # Slack bot can still use them without requiring re-authentication.
        if old_session_id and old_session_id != oidc_session_id:
            migrated = []
            for key in _OAUTH_TOKEN_KEYS:
                value = store.get_session_token(old_session_id, key)
                if value:
                    store.set_session_token(oidc_session_id, key, value)
                    migrated.append(key)
            if migrated:
                logger.info("Migrated OAuth tokens %s from old session to new session for %s", migrated, slack_user_id)

        logger.info("Saved Slack→OIDC mapping: %s -> session %s…", slack_user_id, oidc_session_id[:8])
        return True
    except Exception as exc:
        logger.error("Error saving Slack mapping for %s: %s", slack_user_id, exc)
        return False


def delete_oidc_session_for_slack_user(slack_user_id: str) -> bool:
    """Remove the mapping for *slack_user_id* from the session store."""
    if not slack_user_id:
        return False

    try:
        synthetic_session = f"{_SLACK_SESSION_PREFIX}{slack_user_id}"
        _session_store().clear(synthetic_session)
        logger.info("Deleted Slack→OIDC mapping for %s", slack_user_id)
        return True
    except Exception as exc:
        logger.warning("Error deleting Slack mapping for %s: %s", slack_user_id, exc)
        return False


# ---------------------------------------------------------------------------
# Pending question helpers  (auto-answer after linking)
# ---------------------------------------------------------------------------

def save_pending_question(
    slack_user_id: str,
    channel_id: str,
    thread_ts: str,
    user_input: str,
    event_ts: str = "",
) -> bool:
    """Persist the user's question so it can be answered after linking completes.

    The pending context is stored in the OIDC session store under a synthetic
    session key ``pending_slack_question:{slack_user_id}``.  Its TTL matches
    the link token TTL (15 minutes), so stale questions are cleaned up
    automatically if the user never completes linking.
    """
    if not slack_user_id:
        return False

    try:
        synthetic_session = f"{_PENDING_QUESTION_PREFIX}{slack_user_id}"
        store = _session_store()
        payload = json.dumps({"channel_id": channel_id, "thread_ts": thread_ts, "user_input": user_input, "event_ts": event_ts})
        store.set_session_token(synthetic_session, "payload", payload)
        store.set_expiry(synthetic_session, int(time.time()) + _PENDING_QUESTION_TTL_SECONDS)
        logger.info("Saved pending question for Slack user %s", slack_user_id)
        return True
    except Exception as exc:
        logger.warning("Error saving pending question for %s: %s", slack_user_id, exc)
        return False


def pop_pending_question(slack_user_id: str) -> Optional[dict]:
    """Return and delete the pending question for *slack_user_id*, or None.

    The key is cleared after reading so the question is answered at most once.
    """
    if not slack_user_id:
        return None

    try:
        synthetic_session = f"{_PENDING_QUESTION_PREFIX}{slack_user_id}"
        store = _session_store()
        raw = store.get_session_token(synthetic_session, "payload")
        if not raw:
            return None
        store.clear(synthetic_session)
        return json.loads(raw)
    except Exception as exc:
        logger.warning("Error popping pending question for %s: %s", slack_user_id, exc)
        return None


# ---------------------------------------------------------------------------
# Route: initiate account linking
# ---------------------------------------------------------------------------

@slack_auth_router.get("/link", include_in_schema=False, response_model=None)
async def slack_link_account(
    request: Request,
    background_tasks: BackgroundTasks,
    token: str = "",
) -> RedirectResponse | HTMLResponse:
    """
    Entry point for Slack account linking.

    Accepts a signed *token* (generated by generate_slack_link_token) that
    encodes the Slack user ID.  The token must be unexpired and have a valid
    HMAC signature — this prevents one user from linking their OIDC session
    to an arbitrary Slack user ID.

    If the user is already authenticated (has an active auth-session cookie)
    the mapping is saved immediately and a success page is shown.

    If not authenticated, the user is redirected to OIDC login.  The
    *slack_user_id* is preserved via redirectTo so the callback can complete
    the mapping after login.
    """
    if not token:
        return HTMLResponse(
            content=_render_html("Invalid Link", "This linking URL is missing a token. Please request a new link from the bot.", success=False),
            status_code=400,
        )

    slack_user_id = verify_slack_link_token(token)
    if not slack_user_id:
        return HTMLResponse(
            content=_render_html(
                "Link Expired or Invalid",
                "This linking URL has expired or is invalid. Please mention the bot again to get a fresh link.",
                success=False,
            ),
            status_code=400,
        )

    # Check for an active session cookie
    existing_session_id = request.cookies.get("auth-session")
    if existing_session_id:
        # Validate that the session is still alive in the session store
        try:
            username = _session_store().get_session_token(existing_session_id, "username")
        except Exception:
            username = None

        if username:
            # Save the mapping and show success
            save_oidc_session_for_slack_user(slack_user_id, existing_session_id)
            logger.info("Slack account linked for user '%s' (Slack ID: %s)", username, slack_user_id)
            pending = pop_pending_question(slack_user_id)
            if pending:
                from app.routes.slack import _answer_pending_slack_question
                background_tasks.add_task(
                    _answer_pending_slack_question,
                    slack_user_id=slack_user_id,
                    auth_session_id=existing_session_id,
                    **pending,
                )
                return HTMLResponse(content=_render_html(
                    "Account Linked",
                    f"Your Slack account has been linked to <strong>{username}</strong>. "
                    "Your question is being answered in Slack now.",
                    success=True,
                ))
            return HTMLResponse(content=_render_html(
                "Account Linked",
                f"Your Slack account has been linked to <strong>{username}</strong>. "
                "You can now use the OmniAgent with your credentials.",
                success=True,
            ))

    # Not authenticated – redirect to OIDC login preserving slack_user_id.
    # We pass slack_user_id directly (already verified from the signed token).
    # Use an absolute backend URL so the OIDC callback redirects back to the
    # backend endpoint rather than treating it as a frontend path.
    redirect_after = f"{app_config.backend_url}/auth/slack/callback?slack_user_id={slack_user_id}"
    login_url = f"/auth/oidc/login?redirectTo={quote(redirect_after, safe='')}"
    return RedirectResponse(url=login_url)


# ---------------------------------------------------------------------------
# Route: post-OIDC-login callback  (used as redirectTo after OIDC login)
# ---------------------------------------------------------------------------

@slack_auth_router.get("/callback", include_in_schema=False, response_model=None)
async def slack_link_callback(
    request: Request,
    background_tasks: BackgroundTasks,
    slack_user_id: str = "",
) -> HTMLResponse:
    """
    Called after OIDC login completes when initiated from /auth/slack/link.

    The OIDC callback sets the auth-session cookie; this endpoint reads that
    cookie and writes the Slack→OIDC mapping into Redis.
    """
    if not slack_user_id:
        return HTMLResponse(
            content=_render_html("Error", "Missing <code>slack_user_id</code>.", success=False),
            status_code=400,
        )

    session_id = request.cookies.get("auth-session")
    if not session_id:
        return HTMLResponse(
            content=_render_html(
                "Not Authenticated",
                "Your session could not be found. Please try linking your account again.",
                success=False,
            ),
            status_code=401,
        )

    # Verify the session is valid
    username = None
    try:
        username = _session_store().get_session_token(session_id, "username")
    except Exception as exc:
        logger.warning("Could not verify session during Slack callback: %s", exc)

    if not username:
        return HTMLResponse(
            content=_render_html(
                "Session Expired",
                "Your session has expired. Please try linking your account again.",
                success=False,
            ),
            status_code=401,
        )

    save_oidc_session_for_slack_user(slack_user_id, session_id)
    logger.info("Slack account linked via callback for user '%s' (Slack ID: %s)", username, slack_user_id)

    pending = pop_pending_question(slack_user_id)
    if pending:
        from app.routes.slack import _answer_pending_slack_question
        background_tasks.add_task(
            _answer_pending_slack_question,
            slack_user_id=slack_user_id,
            auth_session_id=session_id,
            **pending,
        )
        return HTMLResponse(content=_render_html(
            "Account Linked",
            f"Your Slack account has been linked to <strong>{username}</strong>. "
            "Your question is being answered in Slack now.",
            success=True,
        ))

    return HTMLResponse(content=_render_html(
        "Account Linked",
        f"Your Slack account has been linked to <strong>{username}</strong>. "
        "You can now return to Slack and use the OmniAgent with your credentials.",
        success=True,
    ))


# ---------------------------------------------------------------------------
# Route: check linking status  (utility / debugging)
# ---------------------------------------------------------------------------

@slack_auth_router.get("/status", include_in_schema=False)
async def slack_link_status(request: Request, slack_user_id: str = "") -> JSONResponse:
    """Check whether a Slack user has already linked their account."""
    if not slack_user_id:
        return JSONResponse({"error": "slack_user_id is required"}, status_code=400)

    session_id = get_oidc_session_for_slack_user(slack_user_id)
    if not session_id:
        return JSONResponse({"linked": False, "slack_user_id": slack_user_id})

    # Try to retrieve the username from the stored session
    username = None
    try:
        username = _session_store().get_session_token(session_id, "username")
    except Exception:
        pass

    return JSONResponse({
        "linked": bool(username),
        "slack_user_id": slack_user_id,
        "username": username,
    })


# ---------------------------------------------------------------------------
# Route: unlink  (utility)
# ---------------------------------------------------------------------------

@slack_auth_router.post("/unlink", include_in_schema=False)
async def slack_unlink_account(request: Request) -> JSONResponse:
    """
    Unlink the caller's OIDC session from its Slack mapping.
    Must be called with the auth-session cookie present.
    """
    session_id = request.cookies.get("auth-session")
    if not session_id:
        return JSONResponse({"error": "Not authenticated"}, status_code=401)

    try:
        username = _session_store().get_session_token(session_id, "username")
    except Exception:
        username = None

    if not username:
        return JSONResponse({"error": "Session not found or expired"}, status_code=401)

    # The mapping key encodes the Slack user ID, but we don't know it here.
    # Store the reverse mapping (oidc_session_id -> slack_user_id) via a token
    # on the OIDC session so we can find it during unlink.
    try:
        slack_user_id = _session_store().get_session_token(session_id, "slack_user_id")
        if slack_user_id:
            delete_oidc_session_for_slack_user(slack_user_id)
            logger.info("Unlinked Slack mapping for user '%s' (Slack ID: %s)", username, slack_user_id)
            return JSONResponse({"success": True, "removed_mappings": 1, "username": username})
        return JSONResponse({"success": True, "removed_mappings": 0, "username": username})
    except Exception as exc:
        logger.error("Error unlinking Slack account for '%s': %s", username, exc)

    return JSONResponse({"error": "Failed to unlink"}, status_code=500)


# ---------------------------------------------------------------------------
# HTML renderer helper
# ---------------------------------------------------------------------------

def _render_html(title: str, body: str, *, success: bool) -> str:
    """Return a minimal HTML page for account linking responses."""
    icon = "✓" if success else "✗"
    color = "#16a34a" if success else "#dc2626"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title} – OmniAgent</title>
  <style>
    *{{box-sizing:border-box;margin:0;padding:0}}
    body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
          display:flex;justify-content:center;align-items:center;
          min-height:100vh;background:#f8fafc}}
    .card{{background:#fff;border-radius:12px;box-shadow:0 4px 24px rgba(0,0,0,.08);
           padding:48px 40px;max-width:420px;width:100%;text-align:center}}
    .icon{{font-size:48px;color:{color};margin-bottom:16px}}
    h1{{font-size:22px;font-weight:700;color:#111;margin-bottom:12px}}
    p{{font-size:15px;color:#555;line-height:1.6}}
  </style>
</head>
<body>
  <div class="card">
    <div class="icon">{icon}</div>
    <h1>{title}</h1>
    <p>{body}</p>
  </div>
</body>
</html>"""
