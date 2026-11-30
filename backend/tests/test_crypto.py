"""
Automated unit tests for encryption/decryption utilities
"""
import pytest
from app.utils.crypto import (
    encrypt_api_key,
    decrypt_api_key,
    mask_api_key,
    CryptoError,
)


def test_encryption_and_decryption_cycle():
    """Verify that encrypting and decrypting restores original plaintext."""
    keys = [
        "gsk_test1234567890abcdefghijklmnopqrstuvwxyz",
        "AIzaSyDemoGoogleGeminiApiKey9876543210ABCDEF",
        "sk-or-v1-abcdef0123456789abcdef0123456789abcdef",
    ]
    for key in keys:
        encrypted = encrypt_api_key(key)
        assert encrypted != key
        assert len(encrypted) > len(key)

        decrypted = decrypt_api_key(encrypted)
        assert decrypted == key


def test_randomized_ciphertext():
    """Fernet includes random IVs, so two encryptions of same key produce different ciphertexts."""
    key = "gsk_identicallookingkey12345"
    c1 = encrypt_api_key(key)
    c2 = encrypt_api_key(key)
    assert c1 != c2
    assert decrypt_api_key(c1) == key
    assert decrypt_api_key(c2) == key


def test_invalid_decryption():
    """Invalid ciphertexts must raise CryptoError."""
    with pytest.raises(CryptoError):
        decrypt_api_key("not-a-valid-fernet-token")

    with pytest.raises(CryptoError):
        decrypt_api_key("")


def test_mask_api_key():
    """Key masking must obscure the middle and never return full plaintext."""
    key = "gsk_abcdef1234567890"
    masked = mask_api_key(key)
    assert "..." in masked
    assert not masked.startswith("gsk_abcdef1234567890")
    assert masked.startswith("gsk_")
    assert masked.endswith("7890")

    # Short key fallback
    short_key = "abc"
    assert mask_api_key(short_key) == "••••••••"
    assert mask_api_key("") == ""
