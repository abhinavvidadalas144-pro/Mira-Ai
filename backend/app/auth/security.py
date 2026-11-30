"""
MIRA Backend - Authentication Security (Password Hashing and JWT Management)
"""
import uuid
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any

import bcrypt
import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError

from app.config.settings import get_settings

logger = logging.getLogger("mira.auth.security")


class AuthSecurityError(Exception):
    """Base exception for authentication security failures."""
    pass


class TokenExpired(AuthSecurityError):
    """Raised when a JWT has expired."""
    pass


class TokenInvalid(AuthSecurityError):
    """Raised when a JWT signature or structure is invalid."""
    pass


def hash_password(password: str) -> str:
    """
    Hash a plaintext password using bcrypt with automatic salt generation.
    Enforces standard bcrypt input constraints.
    """
    if not password:
        raise ValueError("Password cannot be empty.")
    pw_bytes = password.encode("utf-8")
    if len(pw_bytes) > 72:
        raise ValueError("Password cannot exceed 72 bytes.")
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(pw_bytes, salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plaintext password against a stored bcrypt hash.
    Uses constant-time comparison to prevent timing attacks.
    """
    if not plain_password or not hashed_password:
        return False
    try:
        pw_bytes = plain_password.encode("utf-8")
        hash_bytes = hashed_password.encode("utf-8")
        return bcrypt.checkpw(pw_bytes, hash_bytes)
    except Exception as e:
        logger.warning(f"Password verification error: {e}")
        return False


def create_access_token(
    subject: str,
    extra_claims: Optional[Dict[str, Any]] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    Generate a signed JWT access token.
    Claims included:
      - sub: user ID
      - iat: issued at UTC
      - exp: expiration UTC
      - jti: unique token identifier
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload = {
        "sub": str(subject),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    if extra_claims:
        payload.update(extra_claims)

    encoded = jwt.encode(
        payload,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    return encoded


def decode_access_token(token: str) -> Dict[str, Any]:
    """
    Validate and decode a JWT access token.
    Raises TokenExpired or TokenInvalid on failure.
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"require": ["sub", "exp", "iat"]},
        )
        return payload
    except ExpiredSignatureError as e:
        logger.info("Attempted use of expired token")
        raise TokenExpired("Authentication token has expired.") from e
    except InvalidTokenError as e:
        logger.warning(f"Invalid authentication token: {e}")
        raise TokenInvalid("Invalid authentication token.") from e
