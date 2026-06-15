"""
JWT utility functions for backend authentication handling.
Provides centralized JWT decoding and validation logic.
"""

import logging
import time
from typing import Dict, Optional, Any

from fastapi import Request
from jose import JWTError, jwt
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError
from redis.exceptions import TimeoutError as RedisTimeoutError

logger = logging.getLogger(__name__)


def _mask_token_for_logging(token: str) -> str:
    """
    Create a consistent hash of the JWT token for safe debugging.
    
    Args:
        token: The JWT token to hash
        
    Returns:
        Consistent hash identifier for the token
    """
    if not token or len(token) < 20:
        return "[INVALID_TOKEN]"
    
    try:
        import hashlib
        
        # Create SHA256 hash of the token
        token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
        
        # Return first 16 characters for compact logging
        return f"JWT_HASH:{token_hash[:16]}"
        
    except Exception as e:
        # Fallback to truncated token if hashing fails
        return f"JWT_HASH_ERROR({str(e)[:30]}): {token[:8]}...{token[-8:]}"


def _clear_session_safely(session_id: str, reason: str) -> None:
    """Clear session with proper logging and error handling"""
    try:
        # Import here to avoid circular imports
        from app.routes.oidc import oidc_auth_manager

        oidc_auth_manager.session_store.clear(session_id)
        logger.info("Cleared session %s due to: %s", session_id, reason)
    except Exception:
        # Even if clearing fails, log it but don't crash
        logger.exception("Failed to clear session %s", session_id)


def get_session_id_from_request(request: Request) -> Optional[str]:
    """
    Extract session ID from request cookies.

    Args:
        request: FastAPI Request object

    Returns:
        Session ID string if found, None otherwise
    """
    return request.cookies.get("auth-session")


def safe_get_session_token(session_id: str, key: str, max_retries: int = 2) -> Optional[str]:
    """
    Safely get session token with retry logic for infrastructure issues.
    
    Note: OIDC session store manages its own Redis connections independently
    from our custom Redis manager. This function provides retry logic for
    the OIDC session operations without interfering with existing behavior.
    
    Args:
        session_id: Session ID to look up
        key: Token key (e.g., 'id_token', 'username')
        max_retries: Maximum number of retry attempts
        
    Returns:
        Token string if found, None otherwise
    """
    for attempt in range(max_retries + 1):
        try:
            # Import here to avoid circular imports
            from app.routes.oidc import oidc_auth_manager
            
            # Get token from OIDC session store
            # The OIDC session store handles its own Redis connection management
            token = oidc_auth_manager.session_store.get_session_token(session_id, key)
            if token:
                logger.debug("Successfully retrieved session token %s for session %s", key, session_id[:8])
            return token
            
        except (RedisConnectionError, RedisTimeoutError, RedisError) as infra_error:
            # Infrastructure issues - DON'T clear session, just retry
            logger.warning("Infrastructure error getting token %s (attempt %d): %s", key, attempt + 1, infra_error)
            
            if attempt == max_retries:
                logger.error("Failed to retrieve session token %s after %d attempts for session %s", key, max_retries + 1, session_id[:8])
                return None  # Give up, but keep session
            time.sleep(0.1 * (2 ** attempt))  # Exponential backoff
            
        except Exception as e:
            logger.warning("Unexpected error getting session token %s: %s", key, e)
            if attempt == max_retries:
                return None
            time.sleep(0.1)
            
    return None


async def verify_token_with_jwk_fallback(id_token: str) -> Dict[str, Any]:
    """
    Verify JWT token with JWK key rotation fallback handling.
    
    This function wraps the existing oidc_auth_manager.verify_token() method
    to handle JWK rotation by forcing a JWK refresh on ValueError exceptions.
    
    Args:
        id_token: JWT token string to verify
        
    Returns:
        Dict containing verified JWT claims
        
    Raises:
        Exception: If verification fails even after JWK refresh fallback
    """
    from app.routes.oidc import oidc_auth_manager
    
    try:
        # First attempt: use existing verify_token method with all its validation logic
        await oidc_auth_manager.oauth.dex.fetch_jwk_set(force=True)
        decoded_claims = await oidc_auth_manager.verify_token(id_token)
        logger.info("JWT token verified successfully with cached JWK set, token: %s", _mask_token_for_logging(id_token))
        
        return decoded_claims
        
    except ValueError as ve:
        # Check if this looks like a JWK-related error
        error_msg = str(ve).lower()
        if any(jwk_indicator in error_msg for jwk_indicator in [
            "invalid json web key set", 
            "jwk", 
            "key", 
            "signature verification failed"
        ]):
            logger.warning(
                "JWT verification failed with potential JWK error, attempting refresh fallback: %s", 
                ve
            )
            
            try:
                # Force refresh the JWK set cache
                await oidc_auth_manager.oauth.dex.fetch_jwk_set(force=True)
                logger.info("Refreshed JWK set cache, retrying JWT verification")
                
                # Retry verification with refreshed JWK set
                decoded_claims = await oidc_auth_manager.verify_token(id_token)
                logger.info("JWT token verified successfully after JWK refresh")
                return decoded_claims
                
            except Exception as fallback_error:
                logger.error("JWK refresh fallback also failed: %s", fallback_error)
                raise fallback_error
        else:
            # ValueError not related to JWK rotation - re-raise
            logger.error("JWT verification failed with non-JWK ValueError: %s , token: %s", ve, _mask_token_for_logging(id_token))
            raise ve
            
    except Exception as e:
        # Other errors (network, format, expiry, etc.) - re-raise
        logger.error("JWT verification failed with error: %s , token: %s", e, _mask_token_for_logging(id_token))
        raise e


def get_jwt_token_from_session(session_id: str, max_retries: int = 2) -> Optional[str]:
    """
    Get JWT token from Redis using session ID with intelligent retry and clearing logic.

    Args:
        session_id: Session ID to look up
        max_retries: Maximum number of retry attempts

    Returns:
        JWT token string if found and valid, None otherwise
    """
    for attempt in range(max_retries + 1):
        try:
            # Use the new safe method for token retrieval
            token = safe_get_session_token(session_id, "id_token", max_retries)
            if not token:
                return None
                
            # Validate token structure
            jwt.get_unverified_claims(token)
            return token
            
        except JWTError as jwt_error:
            # JWT validation issues - classify error type
            error_msg = str(jwt_error).lower()

            if any(phrase in error_msg for phrase in ["expired", "clock", "time"]):
                # Time-related errors - check clock skew tolerance before clearing session
                logger.warning("Time-related JWT error (attempt %d): %s", attempt + 1, jwt_error)
                
                # Try to apply 5-minute clock skew tolerance
                try:
                    token = safe_get_session_token(session_id, "id_token", 1)  # Get token again for validation
                    if token:
                        unverified_claims = jwt.get_unverified_claims(token)
                        jwt_exp = unverified_claims.get("exp", 0)
                        current_time = int(time.time())
                        time_diff = abs(current_time - jwt_exp)
                        
                        # Allow 5-minute clock skew tolerance
                        if time_diff <= 300:  # 5 minutes = 300 seconds
                            logger.warning("JWT time skew within 5-minute tolerance (%d seconds), allowing token", time_diff)
                            return token
                except Exception:
                    pass
                
                if attempt == max_retries:
                    # Persistent time errors beyond tolerance - likely need re-auth
                    logger.warning("JWT time errors persist after retries, session may need refresh")
                    return None  # Don't clear session aggressively
                time.sleep(0.5)  # Longer delay for time-related retries

            elif any(phrase in error_msg for phrase in ["malformed", "invalid signature", "not found"]):
                # Structural errors - could be temporary Redis/network issue, retry before clearing
                logger.warning("JWT structure error (attempt %d): %s", attempt + 1, jwt_error)
                if attempt == max_retries:
                    # Persistent structure errors - token is truly corrupted
                    logger.error("JWT structure errors persist, clearing session")
                    _clear_session_safely(session_id, "persistent_jwt_corruption")
                    return None
                time.sleep(1.0)  # Longer delay for structural issues

            else:
                # Unknown JWT error - retry but don't clear session
                logger.warning("Unknown JWT error (attempt %d): %s", attempt + 1, jwt_error)
                if attempt == max_retries:
                    # Don't clear session for unknown errors - could be transient
                    logger.warning("Max retries reached for unknown JWT error, keeping session")
                    return None
                time.sleep(0.1)
                
        except Exception as e:
            # Other infrastructure errors - don't clear session
            logger.warning("Failed to get JWT token from Redis for session %s: %s", session_id, e)
            return None

    return None


def get_jwt_token_from_request(request: Request) -> Optional[str]:
    """
    Extract JWT token from request via session lookup.

    Args:
        request: FastAPI Request object

    Returns:
        JWT token string if found, None otherwise
    """
    session_id = get_session_id_from_request(request)
    if not session_id:
        return None

    return get_jwt_token_from_session(session_id)


def decode_jwt_unverified(token: str) -> Optional[dict]:
    """
    Decode JWT token without verification (for logging/debugging only).

    Args:
        token: JWT token string

    Returns:
        Dictionary of JWT claims if successful, None if failed
    """
    try:
        # For username extraction, we don't need to verify signature
        # This is just for logging/debugging purposes
        return jwt.get_unverified_claims(token)
    except Exception as e:  # noqa: BLE001
        msg = f"Failed to decode JWT token: {e}"
        logger.warning(msg)
        return None


def get_username_from_jwt_token(token: str) -> Optional[str]:
    """
    Extract username from JWT token.

    Args:
        token: JWT token string

    Returns:
        Username string if found, None otherwise
    """
    payload = decode_jwt_unverified(token)
    if not payload:
        return None

    # Try username field first
    username = payload.get("username")
    if username:
        return username

    # Try extracting from email
    email = payload.get("email")
    if email:
        return email.split("@")[0]

    return None


def get_username_from_session(session_id: str) -> Optional[str]:
    """
    Get username from Redis session store.

    Args:
        session_id: Session ID to look up

    Returns:
        Username string if found, None otherwise
    """
    try:
        # Import here to avoid circular imports
        from app.routes.oidc import oidc_auth_manager

        # Try to get username directly from session store
        username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
        if username:
            return username

        # Fallback: get from JWT token using improved validation
        jwt_token = get_jwt_token_from_session(session_id)
        if jwt_token:
            return get_username_from_jwt_token(jwt_token)

        return None
    except Exception as e:
        # Infrastructure errors (Redis connection, network issues, etc.) - don't clear session
        logger.warning("Failed to get username from session %s: %s", session_id, e)
        return None


def get_username_from_request(request: Request) -> str:
    """
    Extract username from request for logging/debugging purposes.

    Args:
        request: FastAPI Request object

    Returns:
        Username string if found, "anonymous" otherwise
    """
    # Try to get username from session
    session_id = get_session_id_from_request(request)
    if session_id:
        username = get_username_from_session(session_id)
        if username:
            return username

    # Fallback - check if there's a username in headers (for testing/development)
    username = request.headers.get("X-Username")
    if username:
        return username

    # If no username found, return anonymous
    return "anonymous"


def get_user_groups_from_request(request: Request) -> list[str]:
    """
    Extract user's OIDC groups from the session JWT without re-verification.

    The JWT was already verified at login time; we decode the cached payload
    (base-64 only, no crypto) to read the groups claim.

    Returns:
        List of OIDC group strings; empty list if session/token unavailable.
    """
    import base64
    import json

    from app.agents.config.permissions import DEFAULT_JWT_GROUPS_FIELDS

    session_id = get_session_id_from_request(request)
    if not session_id:
        return []

    id_token = safe_get_session_token(session_id, "id_token")
    if not id_token:
        return []

    try:
        parts = id_token.split(".")
        if len(parts) < 2:
            return []

        payload_b64 = parts[1]
        # Restore padding stripped by JWT encoding
        padding = 4 - len(payload_b64) % 4
        if padding != 4:
            payload_b64 += "=" * padding

        payload = json.loads(base64.b64decode(payload_b64))

        for field in DEFAULT_JWT_GROUPS_FIELDS:
            groups_data = payload.get(field)
            if groups_data:
                if isinstance(groups_data, list):
                    return [g for g in groups_data if isinstance(g, str)]
                if isinstance(groups_data, str):
                    return [groups_data]
        return []
    except Exception:
        return []
