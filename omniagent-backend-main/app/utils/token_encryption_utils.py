"""
Token encryption utilities for OAuth access tokens stored in Redis.

Uses AES-GCM encryption with per-user key derivation from the master
MCP_ENCRYPTION_KEY stored in Vault.

Tokens are stored as JSON: {"n": "<nonce_b64>", "c": "<ciphertext_b64>"}
"""

import base64
import json
import logging
import os
from typing import Optional

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import app_config

logger = logging.getLogger(__name__)


def _get_master_key() -> bytes:
    b64 = app_config.mcp_encryption_key
    if not b64 or not b64.strip():
        raise ValueError("mcp_encryption_key is not configured")
    return base64.b64decode(b64.strip())


def _derive_user_key(user_id: str) -> bytes:
    master = _get_master_key()
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=user_id.encode("utf-8"),
        info=b"mcp-token-enc",
    )
    return hkdf.derive(master)


def encrypt_token(user_id: str, token: str) -> str:
    key = _derive_user_key(user_id)
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    ct = aesgcm.encrypt(nonce, token.encode("utf-8"), None)
    return json.dumps({
        "n": base64.b64encode(nonce).decode("utf-8"),
        "c": base64.b64encode(ct).decode("utf-8"),
    })


def decrypt_token(user_id: str, encrypted_data: str) -> str | None:
    try:
        parsed = json.loads(encrypted_data)
        key = _derive_user_key(user_id)
        nonce = base64.b64decode(parsed["n"])
        ct = base64.b64decode(parsed["c"])
        return AESGCM(key).decrypt(nonce, ct, None).decode("utf-8")
    except Exception as e:
        logger.warning(f"Failed to decrypt token for user {user_id}: {e}")
        return None


def store_encrypted_token(session_id: str, token_key: str, token_value: str) -> None:
    """Encrypt and store an OAuth token in the session store."""
    from app.routes.oidc import oidc_auth_manager

    username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
    if username:
        encrypted = encrypt_token(username, token_value)
        oidc_auth_manager.session_store.set_session_token(session_id, token_key, encrypted)
    else:
        logger.warning(f"No username in session — storing {token_key} unencrypted")
        oidc_auth_manager.session_store.set_session_token(session_id, token_key, token_value)


def cross_store_to_slack_session(session_id: str, token_key: str, token_value: str) -> None:
    """
    After storing a token under the current browser session, also store it under the
    Slack-linked session if it differs. This handles the case where a user re-logged in
    (new session) after linking their Slack account — the Slack bot still looks up tokens
    under the original linked session.

    Uses username-based reverse lookup so this works even when the current session
    does not have slack_user_id written (e.g. after re-login before any Slack interaction).
    """
    try:
        from app.routes.oidc import oidc_auth_manager
        from app.routes.slack_auth import get_oidc_session_for_slack_user, get_slack_user_id_for_username
        username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
        if not username:
            return
        slack_user_id = get_slack_user_id_for_username(username)
        if slack_user_id:
            slack_session = get_oidc_session_for_slack_user(slack_user_id)
            if slack_session and slack_session != session_id:
                store_encrypted_token(slack_session, token_key, token_value)
                logger.info(f"Cross-stored {token_key} to Slack-linked session for user {username}")
    except Exception as exc:
        logger.warning(f"Could not cross-store {token_key} to Slack session: {exc}")


def retrieve_encrypted_token(session_id: str, token_key: str) -> Optional[str]:
    """Retrieve and decrypt an OAuth token from the session store."""
    from app.routes.oidc import oidc_auth_manager

    stored = oidc_auth_manager.session_store.get_session_token(session_id, token_key)
    if not stored:
        return None

    username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
    if not username:
        logger.warning(f"No username in session — cannot decrypt {token_key}")
        return None

    return decrypt_token(username, stored)
