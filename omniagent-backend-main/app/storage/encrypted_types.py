"""
SQLAlchemy encrypted column types.

Provides transparent encryption/decryption for text columns:
- values are encrypted before DB write
- values are decrypted after DB read

Storage format:
    {"v": 1, "n": "<base64-nonce>", "c": "<base64-ciphertext>"}
"""

from __future__ import annotations

import base64
import json
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from app.core.config import app_config, logger


def _derive_portal_skill_key() -> bytes:
    """
    Derive a stable encryption key for portal skill content at rest.
    """
    master_b64 = app_config.chat_encryption_key
    if not master_b64 or not master_b64.strip():
        raise ValueError("chat_encryption_key is not configured")

    master = base64.b64decode(master_b64.strip())
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"portal-skills-file-content",
        info=b"analytics-portal:encrypted-text:v1",
    )
    return hkdf.derive(master)


def _is_encrypted_payload(value: str) -> bool:
    try:
        payload = json.loads(value)
        return isinstance(payload, dict) and "n" in payload and "c" in payload
    except Exception:
        return False


def _encrypt_text(plaintext: str) -> str:
    key = _derive_portal_skill_key()
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
    return json.dumps(
        {
            "v": 1,
            "n": base64.b64encode(nonce).decode("utf-8"),
            "c": base64.b64encode(ciphertext).decode("utf-8"),
        }
    )


def _decrypt_text(ciphertext_json: str) -> str:
    payload = json.loads(ciphertext_json)
    key = _derive_portal_skill_key()
    nonce = base64.b64decode(payload["n"])
    ciphertext = base64.b64decode(payload["c"])
    return AESGCM(key).decrypt(nonce, ciphertext, None).decode("utf-8")


class EncryptedText(TypeDecorator):
    """
    Transparent encrypted text column.

    Backward compatibility behavior:
    - plain text rows (legacy) are returned as-is
    - encrypted rows are decrypted before being returned
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, str):
            value = str(value)

        # Avoid double encryption if caller passes encrypted payload explicitly.
        if _is_encrypted_payload(value):
            return value

        return _encrypt_text(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, str):
            return value

        if not _is_encrypted_payload(value):
            return value

        try:
            return _decrypt_text(value)
        except Exception as exc:
            logger.error("Failed to decrypt encrypted text column: %s", exc)
            # Fail-open for reads to avoid crashing list/detail endpoints.
            return value
