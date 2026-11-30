import base64
import hashlib
import os

from cryptography.fernet import Fernet


def _derive_fernet_key(raw: str) -> bytes:
    """Ensure key is exactly 32 url-safe base64-encoded bytes."""
    # First, test if it is already a valid Fernet key
    try:
        decoded = base64.urlsafe_b64decode(raw.encode("utf-8"))
        if len(decoded) == 32:
            return raw.encode("utf-8")
    except Exception:
        pass
    # If not 32 base64 bytes, derive a deterministic 32-byte key via SHA256
    digest = hashlib.sha256(raw.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def get_fernet() -> Fernet:
    key_str = os.getenv("FERNET_KEY") or os.getenv("TOKEN_ENCRYPTION_KEY") or ""
    if not key_str:
        # Fall back to SUPABASE_SERVICE_ROLE_KEY or a deterministic local default
        key_str = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "handoff-local-fallback-encryption-key-32b"
    valid_key = _derive_fernet_key(key_str)
    return Fernet(valid_key)


def encrypt_secret(plaintext: str) -> str:
    return get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    return get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
