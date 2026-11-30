"""
MIRA Backend - Cryptographic Utilities for API Key Encryption at Rest
"""
import base64
import logging
from cryptography.fernet import Fernet, InvalidToken
from app.config.settings import get_settings

logger = logging.getLogger("mira.crypto")


class CryptoError(Exception):
    """Raised when encryption or decryption fails."""
    pass


def _get_fernet() -> Fernet:
    """Return configured Fernet instance using ENCRYPTION_KEY."""
    settings = get_settings()
    key = settings.ENCRYPTION_KEY
    if not key or key == "CHANGE-THIS-TO-A-RANDOM-ENCRYPTION-KEY":
        raise CryptoError("ENCRYPTION_KEY is not properly configured in settings.")
    try:
        return Fernet(key.encode("utf-8") if isinstance(key, str) else key)
    except Exception as e:
        raise CryptoError(f"Invalid Fernet key configuration: {e}") from e


def encrypt_api_key(plain_key: str) -> str:
    """
    Encrypt a plaintext API key using Fernet symmetric encryption.
    Returns URL-safe base64-encoded ciphertext string.
    """
    if not plain_key:
        raise CryptoError("Cannot encrypt empty key.")
    try:
        f = _get_fernet()
        encrypted_bytes = f.encrypt(plain_key.encode("utf-8"))
        return encrypted_bytes.decode("utf-8")
    except CryptoError:
        raise
    except Exception as e:
        logger.error("Failed to encrypt API key")
        raise CryptoError("Failed to encrypt API key.") from e


def decrypt_api_key(encrypted_key: str) -> str:
    """
    Decrypt a Fernet-encrypted API key string back into plaintext.
    """
    if not encrypted_key:
        raise CryptoError("Cannot decrypt empty ciphertext.")
    try:
        f = _get_fernet()
        decrypted_bytes = f.decrypt(encrypted_key.encode("utf-8"))
        return decrypted_bytes.decode("utf-8")
    except InvalidToken as e:
        logger.error("Decryption failed: invalid token or wrong key")
        raise CryptoError("Decryption failed: corrupted key or invalid secret.") from e
    except CryptoError:
        raise
    except Exception as e:
        logger.error("Unexpected error during decryption")
        raise CryptoError("Decryption failed.") from e


def mask_api_key(plain_key: str) -> str:
    """
    Return a safe preview/masked version of an API key for display.
    Example: 'gsk_abcdef1234567890' -> 'gsk_...7890'
    Never returns the full key.
    """
    if not plain_key:
        return ""
    length = len(plain_key)
    if length <= 8:
        return "••••••••"
    prefix_len = min(4, length // 4)
    suffix_len = min(4, length // 4)
    return f"{plain_key[:prefix_len]}...{plain_key[-suffix_len:]}"
