import logging
import json
import uuid

from authlib.integrations.starlette_client import OAuthError
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from llm_kit.auth import UnauthenticatedError
from starlette.responses import RedirectResponse
from typing import Optional

from app.core.config import app_config
from app.agents.config.permissions import (
    DEFAULT_JWT_GROUPS_FIELDS,
    GLOBAL_ADMIN_GROUPS,
    TILE_ADMIN_ROLES,
)
from app.utils.custom_oidc_manager import CustomOidcManager
from datetime import datetime, timezone


oidc_router = APIRouter()

oidc_auth_manager = CustomOidcManager(
    auth_mode=app_config.auth_mode,
    oidc_provider_wellknown_endpoint=app_config.oidc_provider_wellknown_endpoint,
    oidc_client_id=app_config.oidc_client_id,
    oidc_client_secret=app_config.oidc_client_secret,
    oidc_scopes=app_config.oidc_scopes,
    redis_host=app_config.redis_host,
    redis_port=app_config.redis_port,
    session_secret_key=app_config.session_secret_key,
    redis_use_cluster=app_config.redis_use_cluster,  # Honor config to support local Redis Cluster
)


async def cleanup_existing_user_sessions(username: str, exclude_session: str = None) -> int:
    """
    Clean up existing sessions for a user to prevent multiple active sessions.
    This prevents token conflicts and session validation issues.
    
    Uses SCAN operations instead of KEYS for Redis cluster compatibility.
    
    Args:
        username: Username to clean up sessions for
        exclude_session: Session ID to exclude from cleanup (optional)
        
    Returns:
        Number of sessions cleaned up
    """
    logger = logging.getLogger("uvicorn.error")
    try:
        # Get Redis client with cluster support
        from app.utils.session_manager import _get_redis_client
        redis_client = _get_redis_client()
        
        # Pattern to find all session keys
        session_pattern = f"{oidc_auth_manager.session_store.key_prefix}*"
        
        # Use SCAN instead of KEYS for cluster compatibility and performance
        def safe_scan_sessions(pattern, max_keys=app_config.redis_max_scan_keys if app_config.redis_max_scan_keys > 0 else 1000):
            """Safely scan Redis keys using SCAN command for cluster compatibility."""
            session_keys = []
            cursor = 0
            scanned_count = 0
            
            while scanned_count < max_keys:
                # Use SCAN with configurable count for better performance
                scan_count = min(app_config.redis_scan_count if app_config.redis_scan_count > 0 else 100, max_keys - scanned_count)
                
                try:
                    # SCAN command works with both single Redis and Redis cluster
                    cursor, keys = redis_client.scan(cursor, match=pattern, count=scan_count)
                    session_keys.extend(keys)
                    scanned_count += len(keys)
                    
                    # cursor=0 means we've completed the scan
                    if cursor == 0:
                        break
                        
                except Exception as e:
                    logger.warning(f"Error during SCAN operation: {e}")
                    break
                    
            return session_keys
        
        # Get session keys using cluster-safe SCAN
        session_keys = safe_scan_sessions(session_pattern)
        logger.debug(f"Found {len(session_keys)} total sessions to check for user {username}")
        
        cleanup_count = 0
        for session_key in session_keys:
            try:
                # Handle both string and bytes keys (depending on Redis client configuration)
                if isinstance(session_key, bytes):
                    session_key_str = session_key.decode()
                else:
                    session_key_str = session_key
                    
                # Extract session ID from key
                session_id = session_key_str.replace(oidc_auth_manager.session_store.key_prefix, "")
                
                # Check if this session belongs to our user
                stored_username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
                if stored_username == username and session_id != exclude_session:
                    # Clear this session (but not the excluded one)
                    oidc_auth_manager.session_store.clear(session_id)
                    cleanup_count += 1
                    logger.info(f"Cleaned up existing session {session_id} for user {username}")
                    
            except Exception as e:
                logger.warning(f"Error checking session {session_key}: {e}")
                continue
                
        if cleanup_count > 0:
            logger.info(f"Cleaned up {cleanup_count} existing sessions for user {username}")
        return cleanup_count
        
    except Exception as e:
        logger.error(f"Error during session cleanup for user {username}: {e}")
        return 0


# get_user_info retrieves user information from the JWT token stored in Redis
@oidc_router.get("/auth/user-info")
async def get_user_info(request: Request) -> JSONResponse:
    """
    Extract user information from the JWT token stored in Redis.
    Returns user info including username, email, and token expiration.
    """
    logger = logging.getLogger("uvicorn.error")
    logger.info("GET /auth/user-info called")

    # Get the session ID from the auth-session cookie
    session_id = request.cookies.get("auth-session")
    logger.info(f"Session ID present: {session_id is not None}")

    if not session_id:
        logger.warning("No session ID found in auth-session cookie")
        return JSONResponse(
            status_code=401,
            content={"error": "No session found", "authenticated": False},
        )

    try:
        # Get JWT token from Redis using session ID with improved error handling
        from app.utils.jwt_utils import safe_get_session_token
        id_token = safe_get_session_token(session_id, "id_token", max_retries=3)

        if not id_token:
            logger.warning(f"No JWT token found in Redis for session {session_id}")
            # CRITICAL: Clear the invalid session cookie to prevent "false login" state
            response = JSONResponse(
                status_code=401,
                content={"error": "Session expired or not found", "authenticated": False},
            )
            response.delete_cookie(
                key="auth-session",
                path="/",
                domain=None,
            )
            return response

        # Verify and decode the JWT token with JWK rotation fallback
        from app.utils.jwt_utils import verify_token_with_jwk_fallback
        decoded_claims = await verify_token_with_jwk_fallback(id_token)

        # Extract user information
        email = decoded_claims.get("email", "")
        username = email.split("@")[0] if email else "unknown"

        # Extract groups from JWT claims
        groups = []
        for groups_field in DEFAULT_JWT_GROUPS_FIELDS:
            groups_data = decoded_claims.get(groups_field, [])
            if groups_data:
                if isinstance(groups_data, list):
                    groups.extend(groups_data)
                elif isinstance(groups_data, str):
                    groups.append(groups_data)
                break

        # Determine admin status
        is_superadmin = any(group in GLOBAL_ADMIN_GROUPS for group in groups)
        is_admin = is_superadmin or any(group in TILE_ADMIN_ROLES for group in groups)

        user_info = {
            "authenticated": True,
            "username": username,
            "email": email,
            "name": decoded_claims.get("name", ""),
            "exp": decoded_claims.get("exp"),
            "iat": decoded_claims.get("iat"),
            "iss": decoded_claims.get("iss", ""),
            "aud": decoded_claims.get("aud", ""),
            "is_admin": is_admin,
            "is_superadmin": is_superadmin,
        }

        return JSONResponse(content=user_info)

    except Exception as e:
        msg = f"Error verifying token: {e}"
        logger.exception(msg)
        
        # CRITICAL: Clear the invalid session cookie to prevent "false login" state
        response = JSONResponse(
            status_code=401,
            content={"error": "Invalid or expired session", "authenticated": False},
        )
        response.delete_cookie(
            key="auth-session",
            path="/",
            domain=None,
        )
        return response


@oidc_router.get("/auth/oidc/user-credentials")
async def get_user_credentials(request: Request) -> JSONResponse:
    """
    Get the user's credentials from the JWT token stored in Redis.
    """
    logger = logging.getLogger("uvicorn.error")
    logger.info("GET /auth/oidc/user-credentials called")

    session_id = request.cookies.get("auth-session")
    if not session_id:
        logger.warning("No session ID found in auth-session cookie")
        return JSONResponse(
            status_code=401,
            content={"error": "No session found", "authenticated": False},
        )

    try:
        # Get JWT token from Redis using session ID with improved error handling
        from app.utils.jwt_utils import safe_get_session_token
        id_token = safe_get_session_token(session_id, "id_token", max_retries=3)

        if not id_token:
            logger.warning(f"No JWT token found in Redis for session {session_id}")
            # CRITICAL: Clear the invalid session cookie to prevent "false login" state
            response = JSONResponse(
                status_code=401,
                content={"error": "Session expired or not found", "authenticated": False},
            )
            response.delete_cookie(
                key="auth-session",
                path="/",
                domain=None,
            )
            return response
    

        # Verify the JWT token with JWK rotation fallback
        from app.utils.jwt_utils import verify_token_with_jwk_fallback
        decoded_claims = await verify_token_with_jwk_fallback(id_token)
        groups = decoded_claims.get("groups", [])

        # Check if user have access to the credentials
        allowed_groups = GLOBAL_ADMIN_GROUPS + list(TILE_ADMIN_ROLES.keys())
        can_access = any(group in allowed_groups for group in groups)
        if not can_access:
            return JSONResponse(
                status_code=403,
                content={"error": "Forbidden", "authenticated": True},
            )

        # Get cookie attributes (path and domain from config, expiry from Redis TTL)
        cookie_path = "/"
        # Extract domain from oidc_callback_url
        cookie_domain = None
        if app_config.oidc_callback_url:
            from urllib.parse import urlparse
            parsed_url = urlparse(app_config.oidc_callback_url)
            cookie_domain = parsed_url.netloc if parsed_url.netloc else None
            logger.info(f"Extracted cookie domain from callback URL: {cookie_domain}")
        
        # Calculate cookie expiry from Redis TTL
        # Note: Cookie expires 600 seconds (10 minutes) before Redis session expires
        # This matches the logic in auth_callback: expires=datetime.fromtimestamp(session_expiry - 600)
        cookie_expiry = None
        try:
            # Get Redis client from session store
            redis_client = oidc_auth_manager.session_store.redis_cli
            
            if redis_client:
                # Access the private __get_session_key method using Python name mangling
                # This generates the hashed session key that Redis uses internally
                session_key = oidc_auth_manager.session_store._RedisSessionStore__get_session_key(session_id)
                ttl = redis_client.ttl(session_key)
                logger.info(f"TTL for session {session_id[:8]}: {ttl}s")
                
                if ttl > 0:
                    # Calculate Redis session expiry timestamp (current time + TTL)
                    import time
                    session_expiry_timestamp = int(time.time()) + ttl
                    # Cookie expires 600 seconds (10 minutes) before Redis session
                    cookie_expiry = session_expiry_timestamp - 600
                    logger.info(f"Session TTL: {ttl}s, Session expiry: {session_expiry_timestamp}, Cookie expiry: {cookie_expiry}")
                else:
                    logger.warning(f"Session has invalid TTL: {ttl}")
            else:
                logger.warning("Redis client not available (likely in development mode)")
        except Exception as e:
            logger.warning(f"Error retrieving session TTL: {e}")

        return JSONResponse(content={
            "authenticated": True,
            "jwt-token": id_token,
            "auth-session": session_id,
            "path": cookie_path,
            "domain": cookie_domain,
            "expiry": datetime.fromtimestamp(cookie_expiry, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S%Z"),
        })
        
    except Exception as e:
        msg = f"Error verifying token: {e}"
        logger.exception(msg)
        
        # CRITICAL: Clear the invalid session cookie to prevent "false login" state
        response = JSONResponse(
            status_code=401,
            content={"error": "Invalid or expired session", "authenticated": False},
        )
        response.delete_cookie(
            key="auth-session",
            path="/",
            domain=None,
        )
        return response


# login handles the start of the login flow, hitting the provider's Authorize endpoint
@oidc_router.get("/auth/oidc/login")
async def login(request: Request, redirectTo: Optional[str] = None) -> RedirectResponse:
    # Use configured callback URL to prevent localhost redirects in staging/production
    # Fail fast if not configured rather than using potentially incorrect dynamic URLs
    if not app_config.oidc_callback_url:
        logger = logging.getLogger("uvicorn.error")
        logger.error("OIDC callback URL not configured - check oidc_callback_url in environment config")
        raise ValueError("oidc_callback_url must be configured for OIDC authentication")

    redirect_uri = app_config.oidc_callback_url
    state = {}
    if redirectTo:
        state["redirectTo"] = redirectTo

    logger = logging.getLogger("uvicorn.error")
    logger.info(f"OIDC login redirect URI: {redirect_uri}")
    return await oidc_auth_manager.oauth.dex.authorize_redirect(request, redirect_uri, state=json.dumps(state))


# auth_callback handles the oauth dance's callback exchange for a token
@oidc_router.get("/auth/oidc/callback")
async def auth_callback(request: Request) -> RedirectResponse:
    logger = logging.getLogger("uvicorn.error")
    try:
        token = await oidc_auth_manager.oauth.dex.authorize_access_token(request)
    except OAuthError as e:
        # Do not log request.headers or full query params - they may carry session cookies,
        # Authorization bearers, or OIDC state/code values that are effectively credentials.
        safe_query_keys = sorted(request.query_params.keys())
        logger.exception(f"OIDC OAuthError during token exchange: {e!r}")  # noqa: G004, TRY401
        logger.error(f"OIDC callback query param keys: {safe_query_keys}")  # noqa: G004
        raise UnauthenticatedError from e
    user = token.get("userinfo")
    if not user:
        logger.error("OIDC callback: No userinfo found in token.")
        raise ValueError
    # can do extra checks/ authorize with user at this stage if needed
    # we're skipping this for the poc

    # Get the OIDC id_token (JWT) for backend authentication
    id_token = token.get("id_token")
    if not id_token:
        logger.error("OIDC callback: No id_token found in token.")
        msg = "No id_token in OIDC response"
        raise ValueError(msg)

    # Verify and decode the JWT token with JWK rotation fallback
    from app.utils.jwt_utils import verify_token_with_jwk_fallback
    decoded_claims = await verify_token_with_jwk_fallback(id_token)

    username = decoded_claims.get("email").split("@")[0]
    expiry = decoded_claims.get("exp")

    # Generate a unique session ID
    session_id = str(uuid.uuid4())

    logger.info(f"Creating session {session_id} for user {username}")
    logger.info(f"JWT token size: {len(id_token)} bytes")

    # Store tokens in Redis using session ID as key
    oidc_auth_manager.session_store.set_session_token(
        session_id, "access_token", token.get("access_token")
    )
    oidc_auth_manager.session_store.set_session_token(session_id, "id_token", id_token)

    if token.get("refresh_token"):
        oidc_auth_manager.session_store.set_session_token(
            session_id, "refresh_token", token.get("refresh_token")
        )

    # Also store username for easy lookup
    oidc_auth_manager.session_store.set_session_token(session_id, "username", username)

    # If this user has a Slack account linked, re-propagate the mapping to the new session
    # so the Slack bot and OAuth cross-store helpers pick up the correct session.
    try:
        from app.routes.slack_auth import get_slack_user_id_for_username, save_oidc_session_for_slack_user
        slack_user_id = get_slack_user_id_for_username(username)
        if slack_user_id:
            save_oidc_session_for_slack_user(slack_user_id, session_id)
            logger.info(f"Updated Slack→OIDC mapping to new session for user {username}")
    except Exception as _slack_err:
        logger.warning(f"Could not propagate Slack mapping to new session: {_slack_err}")

    # CRITICAL FIX: Use standardized 24-hour session TTL instead of JWT expiry (which causes 1-2 min logouts)
    # session_expiry = int(time.time()) + SESSION_TTL_SECONDS
    session_expiry = expiry - 3600
    # print(f"Expiry: {expiry}")
    # print(f"Session expiry: {session_expiry}")
    oidc_auth_manager.session_store.set_expiry(session_id, session_expiry)

    # VALIDATION: Verify session was created properly to prevent "false login" states
    try:
        # Immediately verify we can retrieve the session data we just stored
        verification_id_token = oidc_auth_manager.session_store.get_session_token(session_id, "id_token")
        verification_username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
        
        if not verification_id_token or not verification_username:
            logger.error(f"Session validation failed immediately after creation for {username}")
            raise ValueError("Session creation validation failed")
            
        logger.info(f"Session validation successful for {username}: session {session_id}")

    except Exception as e:
        logger.error(f"Session validation failed for {username}: {e}")
        # Clean up the failed session attempt
        try:
            oidc_auth_manager.session_store.clear(session_id)
        except Exception:
            pass
        raise HTTPException(status_code=500, detail="Session creation failed")

    # Parse state for redirect info
    state = json.loads(request.query_params.get("state", "{}"))
    
    # Create a proper HTTP redirect response to the frontend (omniagent-web)
    redirect_url = app_config.frontend_url
    redirect_to = state.get("redirectTo", None)
    if redirect_to:
        # Most redirectTo values are relative frontend paths (e.g. "/shared-chat/abc123")
        # and are forwarded to the frontend as a query param so omniagent-web can navigate
        # the user to the right page after login.
        #
        # The Slack account-linking flow is the one current exception: when a Slack user
        # clicks the link-account URL without an active browser session, slack_auth.py
        # encodes the absolute backend URL (e.g.
        # "https://analytics-portal.stg…/auth/slack/callback?slack_user_id=U…") as
        # redirectTo so the OIDC callback sends the browser back to the *backend*
        # /auth/slack/callback endpoint (not the frontend).  That endpoint then saves the
        # slack_user_id → OIDC session mapping and triggers the pending-question answer.
        # Without this branch the absolute URL would be appended to frontend_url and the
        # browser would land on the wrong host entirely.
        if redirect_to.startswith("http://") or redirect_to.startswith("https://"):
            redirect_url = redirect_to
        else:
            redirect_url = f"{redirect_url}?redirectTo={redirect_to}"

    logger.info(f"Redirecting to frontend: {redirect_url}")

    response = RedirectResponse(
        url=redirect_url,
        status_code=302
    )

    # Set a simple session ID cookie (much smaller than JWT)
    logger.info(f"session expiry : {session_expiry}, jwt_expiry: {expiry} ")
    logger.info(f"datetime expiry: {datetime.fromtimestamp(session_expiry - 600, tz=timezone.utc)}")
    response.set_cookie(
        key="auth-session",
        value=session_id,
        # max_age=SESSION_TTL_SECONDS,  # Use standardized session TTL
        expires=datetime.fromtimestamp(session_expiry - 600, tz=timezone.utc),
        httponly=False,  # Allow frontend JavaScript access for basic checks
        secure=True,  # Required for cross-site cookies (omniagent-web is on different domain)
        samesite="none",  # Required for cross-site fetch/XHR
        path="/",
    )

    return response


# logout clears ALL user sessions to prevent stale data issues
@oidc_router.post("/auth/oidc/logout")
async def logout(request: Request) -> RedirectResponse:
    logger = logging.getLogger("uvicorn.error")
    logger.info("POST /auth/oidc/logout called")

    # Get the session ID from the auth-session cookie
    session_id = request.cookies.get("auth-session")
    username = None

    if session_id:
        try:
            # Get username BEFORE clearing the session (crucial for cleanup)
            username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
            logger.info(f"Logout requested for user: {username}")
            
            # Clear the current session from Redis
            oidc_auth_manager.session_store.clear(session_id)
            logger.info(f"Cleared current session: {session_id}")
            
        except Exception as e:
            logger.warning(f"Error clearing current session during logout: {e}")


    # Create a proper HTTP redirect response
    response = RedirectResponse(
        url=app_config.auth_login_redirect,  
        status_code=302
    )

    # Clear the session cookie
    response.delete_cookie(
        key="auth-session",
        path="/",
        domain=None,  # Use None for all domains
    )

    return response


@oidc_router.get("/auth/debug/jwt")
async def debug_jwt_token(request: Request) -> JSONResponse:
    """
    Debug endpoint to inspect JWT token contents and group extraction.
    """
    logger = logging.getLogger("uvicorn.error")
    
    # Get the session ID from the auth-session cookie
    session_id = request.cookies.get("auth-session")
    
    if not session_id:
        return JSONResponse(
            status_code=401,
            content={"error": "No session found", "authenticated": False}
        )
    
    try:
        # Get JWT token from Redis
        from app.utils.jwt_utils import safe_get_session_token, verify_token_with_jwk_fallback
        from app.agents.config.permissions import DEFAULT_JWT_GROUPS_FIELDS
        
        id_token = safe_get_session_token(session_id, "id_token", max_retries=3)
        if not id_token:
            return JSONResponse(
                status_code=401,
                content={"error": "No JWT token found in session", "session_id": session_id[:8] + "..."}
            )
        
        # Decode and verify JWT
        decoded_claims = await verify_token_with_jwk_fallback(id_token)
        
        # Extract groups using the same logic as permission system
        groups = []
        groups_source = None
        for groups_field in DEFAULT_JWT_GROUPS_FIELDS:
            groups_data = decoded_claims.get(groups_field, [])
            if groups_data:
                if isinstance(groups_data, list):
                    groups.extend(groups_data)
                elif isinstance(groups_data, str):
                    groups.append(groups_data)
                groups_source = groups_field
                break
        
        # Get username
        username = decoded_claims.get("email", "").split("@")[0] if decoded_claims.get("email") else "unknown"
        
        debug_info = {
            "authenticated": True,
            "session_id": session_id[:8] + "...",
            "username": username,
            "jwt_claims": {
                "email": decoded_claims.get("email"),
                "name": decoded_claims.get("name"),
                "iss": decoded_claims.get("iss"),
                "aud": decoded_claims.get("aud"),
                "exp": decoded_claims.get("exp"),
                "iat": decoded_claims.get("iat")
            },
            "groups": {
                "extracted_groups": groups,
                "groups_source_field": groups_source,
                "available_group_fields": {field: decoded_claims.get(field) for field in DEFAULT_JWT_GROUPS_FIELDS},
                "search_fields": DEFAULT_JWT_GROUPS_FIELDS
            },
            "permissions": {
                "has_groups": len(groups) > 0,
                "group_count": len(groups)
            }
        }
        
        return JSONResponse(debug_info)
        
    except Exception as e:
        logger.error(f"Error in JWT debug endpoint: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to debug JWT: {str(e)}"}
        )


@oidc_router.get("/auth/debug/redis")
async def debug_redis_sessions(request: Request) -> JSONResponse:
    """
    Debug endpoint to inspect all Redis session data for troubleshooting stale data issues.
    """
    logger = logging.getLogger("uvicorn.error")
    
    # Get the session ID from the auth-session cookie
    current_session_id = request.cookies.get("auth-session")
    
    if not current_session_id:
        return JSONResponse(
            status_code=401,
            content={"error": "No current session found", "authenticated": False}
        )
    
    try:
        # Get current user info
        current_username = oidc_auth_manager.session_store.get_session_token(current_session_id, "username")
        if not current_username:
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid current session", "authenticated": False}
            )
        
        # Get all session keys from Redis using cluster-safe SCAN
        redis_client = oidc_auth_manager.session_store.redis_cli
        session_pattern = f"{oidc_auth_manager.session_store.key_prefix}*"
        
        # Use SCAN instead of KEYS for cluster compatibility
        def safe_scan_debug_sessions():
            """Safely scan Redis session keys for debug endpoint."""
            keys = []
            cursor = 0
            max_keys = app_config.redis_max_scan_keys if app_config.redis_max_scan_keys > 0 else 1000
            
            while len(keys) < max_keys:
                try:
                    scan_count = min(app_config.redis_scan_count if app_config.redis_scan_count > 0 else 100,
                                   max_keys - len(keys))
                    cursor, scanned_keys = redis_client.scan(cursor, match=session_pattern, count=scan_count)
                    keys.extend(scanned_keys)
                    if cursor == 0:
                        break
                except Exception as e:
                    logger.warning(f"Error during debug session SCAN: {e}")
                    break
            return keys
            
        all_session_keys = safe_scan_debug_sessions()
        
        current_user_sessions = []
        other_user_sessions = []
        stale_sessions = []
        
        for session_key in all_session_keys:
            try:
                # Handle both string and bytes keys (depending on Redis client configuration)
                if isinstance(session_key, bytes):
                    session_key_str = session_key.decode()
                else:
                    session_key_str = session_key
                    
                # Extract session ID from key
                session_id = session_key_str.replace(oidc_auth_manager.session_store.key_prefix, "")
                
                # Get session info
                stored_username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
                id_token = oidc_auth_manager.session_store.get_session_token(session_id, "id_token")
                
                session_info = {
                    "session_id": session_id[:8] + "...",
                    "username": stored_username or "unknown",
                    "has_id_token": bool(id_token),
                    "is_current": session_id == current_session_id
                }
                
                # Try to get TTL info
                try:
                    ttl = redis_client.ttl(session_key)
                    session_info["ttl_seconds"] = ttl
                    if ttl > 0:
                        session_info["expires_in"] = f"{ttl // 3600}h {(ttl % 3600) // 60}m"
                    elif ttl == -1:
                        session_info["expires_in"] = "never"
                    else:
                        session_info["expires_in"] = "expired"
                        stale_sessions.append(session_info)
                except Exception:
                    session_info["ttl_seconds"] = "unknown"
                
                if stored_username == current_username:
                    current_user_sessions.append(session_info)
                else:
                    other_user_sessions.append(session_info)
                    
            except Exception as e:
                logger.warning(f"Error inspecting session {session_key}: {e}")
                continue
        
        debug_info = {
            "current_session": current_session_id[:8] + "...",
            "current_username": current_username,
            "redis_stats": {
                "total_session_keys": len(all_session_keys),
                "current_user_sessions": len(current_user_sessions),
                "other_user_sessions": len(other_user_sessions),
                "stale_sessions": len(stale_sessions)
            },
            "current_user_sessions": current_user_sessions,
            "other_user_sessions": other_user_sessions[:5],  # Limit to first 5 for brevity
            "stale_sessions": stale_sessions
        }
        
        return JSONResponse(debug_info)
        
    except Exception as e:
        logger.error(f"Error in Redis debug endpoint: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to debug Redis: {str(e)}"}
        )


@oidc_router.get("/auth/sessions/info")
async def get_session_info(request: Request) -> JSONResponse:
    """
    Get information about current user's sessions for debugging.
    """
    logger = logging.getLogger("uvicorn.error")
    
    # Get the session ID from the auth-session cookie
    session_id = request.cookies.get("auth-session")
    
    if not session_id:
        return JSONResponse(
            status_code=401,
            content={"error": "No session found", "authenticated": False}
        )
    
    try:
        # Get username from current session
        username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
        if not username:
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid session", "authenticated": False}
            )
        
        # Get all session keys from Redis to find user's sessions using cluster-safe SCAN
        from app.utils.session_manager import _get_redis_client
        redis_client = _get_redis_client()
        session_pattern = f"{oidc_auth_manager.session_store.key_prefix}*"
        
        # Use SCAN instead of KEYS for cluster compatibility
        def safe_scan_user_sessions():
            """Safely scan Redis session keys for user sessions."""
            keys = []
            cursor = 0
            max_keys = app_config.redis_max_scan_keys if app_config.redis_max_scan_keys > 0 else 1000
            
            while len(keys) < max_keys:
                try:
                    scan_count = min(app_config.redis_scan_count if app_config.redis_scan_count > 0 else 100,
                                   max_keys - len(keys))
                    cursor, scanned_keys = redis_client.scan(cursor, match=session_pattern, count=scan_count)
                    keys.extend(scanned_keys)
                    if cursor == 0:
                        break
                except Exception as e:
                    logger.warning(f"Error during user session SCAN: {e}")
                    break
            return keys
            
        session_keys = safe_scan_user_sessions()
        
        user_sessions = []
        total_sessions = 0
        
        for session_key in session_keys:
            try:
                # Extract session ID from key
                other_session_id = session_key.decode().replace(oidc_auth_manager.session_store.key_prefix, "")
                
                # Check if this session belongs to our user
                stored_username = oidc_auth_manager.session_store.get_session_token(other_session_id, "username")
                if stored_username == username:
                    # Get session info
                    id_token = oidc_auth_manager.session_store.get_session_token(other_session_id, "id_token")
                    
                    session_info = {
                        "session_id": other_session_id[:8] + "...",
                        "is_current": other_session_id == session_id,
                        "has_token": bool(id_token),
                        "username": stored_username
                    }
                    user_sessions.append(session_info)
                
                total_sessions += 1
                    
            except Exception as e:
                logger.warning(f"Error checking session {session_key}: {e}")
                continue
        
        return JSONResponse({
            "authenticated": True,
            "current_session": session_id[:8] + "...",
            "username": username,
            "user_sessions": user_sessions,
            "user_session_count": len(user_sessions),
            "total_sessions_in_redis": total_sessions
        })
        
    except Exception as e:
        logger.error(f"Error getting session info: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to get session info"}
        )


@oidc_router.post("/auth/sessions/cleanup")  
async def cleanup_user_sessions(request: Request) -> JSONResponse:
    """
    Clean up all sessions for the current user except the current one.
    """
    logger = logging.getLogger("uvicorn.error")
    
    # Get the session ID from the auth-session cookie
    current_session_id = request.cookies.get("auth-session")
    
    if not current_session_id:
        return JSONResponse(
            status_code=401,
            content={"error": "No session found", "authenticated": False}
        )
    
    try:
        # Get username from current session
        username = oidc_auth_manager.session_store.get_session_token(current_session_id, "username")
        if not username:
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid session", "authenticated": False}
            )
        
        # Clean up all sessions except current one
        cleanup_count = await cleanup_existing_user_sessions(username, exclude_session=current_session_id)
        
        return JSONResponse({
            "success": True,
            "message": f"Cleaned up {cleanup_count} other sessions",
            "cleaned_sessions": cleanup_count,
            "current_session_preserved": True
        })
        
    except Exception as e:
        logger.error(f"Error cleaning up sessions: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to cleanup sessions"}
        )


@oidc_router.post("/auth/sessions/cleanup-stale")
async def cleanup_stale_sessions(request: Request) -> JSONResponse:
    """
    Clean up stale/expired sessions from Redis to prevent login issues.
    Requires valid authentication to prevent abuse.
    """
    logger = logging.getLogger("uvicorn.error")
    
    # Get the session ID from the auth-session cookie
    current_session_id = request.cookies.get("auth-session")
    
    if not current_session_id:
        return JSONResponse(
            status_code=401,
            content={"error": "Authentication required", "authenticated": False}
        )
    
    try:
        # Verify current session is valid
        current_username = oidc_auth_manager.session_store.get_session_token(current_session_id, "username")
        if not current_username:
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid session", "authenticated": False}
            )
        
        # Get all session keys from Redis using cluster-safe SCAN
        from app.utils.session_manager import _get_redis_client
        redis_client = _get_redis_client()
        session_pattern = f"{oidc_auth_manager.session_store.key_prefix}*"
        
        # Use SCAN instead of KEYS for cluster compatibility
        def safe_scan_stale_cleanup_sessions():
            """Safely scan Redis session keys for stale cleanup."""
            keys = []
            cursor = 0
            max_keys = app_config.redis_max_scan_keys if app_config.redis_max_scan_keys > 0 else 1000
            
            while len(keys) < max_keys:
                try:
                    scan_count = min(app_config.redis_scan_count if app_config.redis_scan_count > 0 else 100,
                                   max_keys - len(keys))
                    cursor, scanned_keys = redis_client.scan(cursor, match=session_pattern, count=scan_count)
                    keys.extend(scanned_keys)
                    if cursor == 0:
                        break
                except Exception as e:
                    logger.warning(f"Error during stale cleanup SCAN: {e}")
                    break
            return keys
            
        all_session_keys = safe_scan_stale_cleanup_sessions()
        
        stale_cleanup_count = 0
        orphan_cleanup_count = 0
        
        for session_key in all_session_keys:
            try:
                # Handle both string and bytes keys (depending on Redis client configuration)
                if isinstance(session_key, bytes):
                    session_key_str = session_key.decode()
                else:
                    session_key_str = session_key
                    
                # Extract session ID from key
                session_id = session_key_str.replace(oidc_auth_manager.session_store.key_prefix, "")
                
                # Skip current session
                if session_id == current_session_id:
                    continue
                
                # Check if session is expired (TTL <= 0)
                ttl = redis_client.ttl(session_key)
                if ttl == 0 or ttl == -2:  # -2 means key doesn't exist, 0 means expired
                    oidc_auth_manager.session_store.clear(session_id)
                    stale_cleanup_count += 1
                    logger.info(f"Cleaned up expired session: {session_id}")
                    continue
                
                # Check if session has missing username (orphaned)
                stored_username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
                if not stored_username:
                    oidc_auth_manager.session_store.clear(session_id)
                    orphan_cleanup_count += 1
                    logger.info(f"Cleaned up orphaned session: {session_id}")
                    continue
                    
            except Exception as e:
                logger.warning(f"Error checking session {session_key} for stale cleanup: {e}")
                continue
        
        total_cleaned = stale_cleanup_count + orphan_cleanup_count
        
        return JSONResponse({
            "success": True,
            "message": f"Cleaned up {total_cleaned} stale sessions",
            "stale_sessions_cleaned": stale_cleanup_count,
            "orphan_sessions_cleaned": orphan_cleanup_count,
            "total_cleaned": total_cleaned,
            "current_user": current_username
        })
        
    except Exception as e:
        logger.error(f"Error during stale session cleanup: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to cleanup stale sessions"}
        )


# oidc_provider_config returns the OIDC provider's well-known configuration
@oidc_router.get("/auth/oidc/.well-known/openid-configuration")
async def oidc_provider_config() -> JSONResponse:
    """
    Fetch and return the OIDC provider's well-known configuration.
    This endpoint acts as a proxy to the configured OIDC provider's discovery document.
    Useful for debugging and allowing clients to discover OIDC provider capabilities.
    """
    logger = logging.getLogger("uvicorn.error")
    logger.info("GET /auth/oidc/.well-known/openid-configuration called")

    if not app_config.oidc_provider_wellknown_endpoint:
        logger.error("OIDC provider well-known endpoint not configured")
        return JSONResponse(
            status_code=500,
            content={"error": "OIDC provider well-known endpoint not configured"}
        )

    try:
        # Fetch the OIDC provider's well-known configuration
        logger.info(f"Fetching OIDC configuration from: {app_config.oidc_provider_wellknown_endpoint}")
        metadata = await oidc_auth_manager.oauth.dex.load_server_metadata()

        logger.info("Successfully fetched OIDC provider configuration")
        return JSONResponse(content=metadata)

    except Exception as e:
        logger.exception(f"Error fetching OIDC provider configuration: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "error": "Failed to fetch OIDC provider configuration",
                "provider_endpoint": app_config.oidc_provider_wellknown_endpoint,
                "details": str(e)
            }
        )


@oidc_router.get("/auth/user-groups")
async def get_user_groups(request: Request) -> JSONResponse:
    """
    Get the current user's groups/roles from their session.
    
    Returns:
        JSON response with username and groups
    """
    logger = logging.getLogger("uvicorn.error")
    logger.info("GET /auth/user-groups called")
    
    try:
        from app.services.auth_service import AuthService
        username, groups = await AuthService.extract_user_info_from_request(request)
        
        logger.info(f"User '{username}' groups: {groups}")
        
        return JSONResponse({
            "username": username,
            "groups": groups
        })
        
    except Exception as e:
        logger.exception(f"Error extracting user groups: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to extract user groups", "details": str(e)}
        )
