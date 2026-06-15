import asyncio
import logging

from app.agents.config.permissions import DEFAULT_JWT_GROUPS_FIELDS

logger = logging.getLogger(__name__)


def _resolve_oidc_username(slack_user_id: str, auth_session_id: str | None) -> str:
    """Return the OIDC username for a linked user, or 'slack:{id}' fallback."""
    username = f"slack:{slack_user_id}"
    if auth_session_id:
        try:
            from app.routes.oidc import oidc_auth_manager
            oidc_username = oidc_auth_manager.session_store.get_session_token(auth_session_id, "username")
            if oidc_username:
                username = oidc_username
        except Exception:
            logger.debug("Could not resolve OIDC username for session %s", auth_session_id)
    return username


async def _resolve_oidc_groups(auth_session_id: str | None) -> list[str]:
    """Return OIDC groups for a linked account, or [] on failure (same semantics as web / MCP permission).

    Uses ``safe_get_session_token`` with retries then ``verify_token_with_jwk_fallback`` so
    group-based tile access matches HTTP ADK (not raw Redis session blobs). JWT public keys
    are cached in-process by the verifier — this is intentional parity, not redundant work.
    """
    if not auth_session_id:
        return []
    try:
        from app.utils.jwt_utils import (
            safe_get_session_token,
            verify_token_with_jwk_fallback,
        )

        id_token = await asyncio.to_thread(
            safe_get_session_token, auth_session_id, "id_token", max_retries=3
        )
        if not id_token:
            return []

        decoded = await verify_token_with_jwk_fallback(id_token)
        for field in DEFAULT_JWT_GROUPS_FIELDS:
            raw = decoded.get(field)
            if not raw:
                continue
            if isinstance(raw, list):
                return list(raw)
            if isinstance(raw, str):
                return [raw]
        return []
    except Exception:
        logger.debug("Could not resolve OIDC groups for session %s", auth_session_id, exc_info=True)
        return []
