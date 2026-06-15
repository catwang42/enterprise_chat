import base64
import binascii
import os
from typing import Tuple

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

from app.core.config import app_config, logger  # your AppConfig singleton


def _get_master_key() -> bytes:
    b64 = app_config.chat_encryption_key
    if not b64 or not b64.strip():
        raise ValueError(
            "chat_encryption_key is not configured. Set it in configs/secret.ini"
        )
    return base64.b64decode(b64.strip())


def derive_user_key(user_id: str) -> bytes:
    """
    Deterministically derive a per-user key from master key using HKDF.
    """
    master = _get_master_key()
    salt = user_id.encode("utf-8")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,  # 256-bit AES key
        salt=salt,
        info=b"llm-msg-e2e",
    )
    return hkdf.derive(master)


def encrypt_for_user(user_id: str, plaintext: str, aad: bytes = b"") -> Tuple[str, str]:
    """
    Encrypt plaintext for a given user with AES-GCM.
    Returns (nonce_b64, ciphertext_b64).
    """
    # Get Key
    key = derive_user_key(user_id)

    # Bitwise encryption
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)  # 96-bit nonce
    ct = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad or None)

    # Serialize to base64 string
    nonce_b64 = base64.b64encode(nonce).decode("utf-8")
    ct_b64 = base64.b64encode(ct).decode("utf-8")

    return nonce_b64, ct_b64


def decrypt_for_user(user_id: str, nonce_b64: str, ciphertext_b64: str, aad: bytes = b"") -> str:
    """
    Decrypt ciphertext for a given user with AES-GCM.

    Raises:
        InvalidTag: When decryption fails (wrong key, wrong nonce, corrupted data, or AAD mismatch).
        ValueError: When inputs are invalid or master key is not configured.
    """
    try:
        if not user_id:
            raise ValueError("user_id cannot be empty for decryption")
        if not nonce_b64 or not ciphertext_b64:
            raise ValueError("nonce and ciphertext cannot be empty")

        key = derive_user_key(user_id)

        nonce = base64.b64decode(nonce_b64.strip().encode("utf-8"))
        if len(nonce) != 12:
            raise ValueError(
                f"Invalid nonce length: expected 12 bytes for AES-GCM, got {len(nonce)}"
            )

        ciphertext = base64.b64decode(ciphertext_b64.strip().encode("utf-8"))
        if len(ciphertext) < 16:
            raise ValueError(
                f"Invalid ciphertext length: expected at least 16 bytes (ciphertext+tag), got {len(ciphertext)}"
            )

        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, aad or None)
        return plaintext.decode("utf-8")

    except InvalidTag:
        logger.error(
            "decrypt_for_user failed (InvalidTag): key/nonce/ciphertext mismatch. "
            "Possible causes: different chat_encryption_key, user_id format change, or corrupted data. "
            "user_id=%r",
            user_id,
        )
        raise
    except (ValueError, binascii.Error) as e:
        logger.error("decrypt_for_user validation/base64 error: %s", e)
        raise
    except Exception as e:
        logger.error("decrypt_for_user error: %s (type=%s)", e, type(e).__name__)
        raise
