"""
Authentication and HTTP utilities for the analytics portal.
"""

import logging
from contextlib import contextmanager
from typing import Optional

from fastapi import Request
from opentelemetry import context as otel_context
from opentelemetry.context import _SUPPRESS_INSTRUMENTATION_KEY

logger = logging.getLogger(__name__)


def extract_auth_session_id(http_request: Request) -> Optional[str]:
    """Extract authentication session ID from cookies for JWT token retrieval."""
    auth_session_id = http_request.cookies.get("auth-session")
    logger.info(f"🔍 Authentication session ID from cookies: {auth_session_id}")
    return auth_session_id


async def authenticate_user(
    http_request: Request,
) -> Optional[tuple[str, list[str]]]:
    """Resolve (username, groups) from the request's auth-session cookie.

    Returns None when the cookie is missing, the JWT lookup fails, or the
    token doesn't carry a username. Callers decide how to respond (401 with
    cookie-clear, HTTPException, etc.) — this helper intentionally doesn't
    couple itself to a single failure response shape.
    """
    from app.utils.jwt_utils import (
        safe_get_session_token,
        verify_token_with_jwk_fallback,
    )

    auth_session_id = extract_auth_session_id(http_request)
    if not auth_session_id:
        return None
    id_token = safe_get_session_token(auth_session_id, "id_token", max_retries=3)
    if not id_token:
        return None
    try:
        claims = await verify_token_with_jwk_fallback(id_token)
    except Exception as e:
        logger.warning("authenticate_user: JWT verification failed: %s", e)
        return None
    username = claims.get("preferred_username", "")
    if not username:
        return None
    groups = claims.get("groups", []) or []
    return username, groups


@contextmanager
def suppress_otel_instrumentation():
    """Suppress all OpenTelemetry instrumentation within this context."""
    token = otel_context.attach(
        otel_context.set_value(_SUPPRESS_INSTRUMENTATION_KEY, True)
    )
    try:
        yield
    finally:
        otel_context.detach(token)
