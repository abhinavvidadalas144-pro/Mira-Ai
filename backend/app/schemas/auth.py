"""
MIRA Backend - Authentication Schemas
"""
from typing import Optional
from pydantic import BaseModel, Field

from app.schemas.user import UserResponse


class LoginRequest(BaseModel):
    """Credentials payload for login (supports either email or username)."""
    username_or_email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """Successful authentication response with JWT and user profile."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
