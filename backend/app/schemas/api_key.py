"""
MIRA Backend - User API Key Configuration Schemas
"""
from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, Field, ConfigDict

SupportedProvider = Literal["groq", "gemini", "openrouter"]


class ApiKeyBase(BaseModel):
    """Base API configuration attributes."""
    provider: str = Field(..., min_length=2, max_length=50)
    selected_model: Optional[str] = Field(None, max_length=100)
    custom_endpoint: Optional[str] = Field(None, max_length=255)


class ApiKeyCreate(ApiKeyBase):
    """Schema for onboarding or setting an AI provider API key."""
    api_key: str = Field(..., min_length=4, max_length=256, description="Plaintext API key from user")


class ApiKeyUpdate(BaseModel):
    """Schema for updating an existing provider configuration."""
    api_key: Optional[str] = Field(None, min_length=4, max_length=256)
    selected_model: Optional[str] = Field(None, max_length=100)
    custom_endpoint: Optional[str] = Field(None, max_length=255)
    is_active: Optional[bool] = None


class ApiKeyResponse(BaseModel):
    """
    Public response schema for API configuration.
    Strictly excludes the plaintext API key and encrypted cipher.
    Only provides safe metadata and a masked preview.
    """
    model_config = ConfigDict(from_attributes=True)

    id: str
    provider: str
    selected_model: Optional[str] = None
    custom_endpoint: Optional[str] = None
    is_active: bool
    key_preview: str = Field(..., description="Masked preview, e.g. 'gsk_...a1b2'")
    created_at: datetime
    updated_at: datetime


class TestConnectionRequest(BaseModel):
    """Payload to test AI provider credentials before or after saving."""
    provider: str = Field(..., min_length=2, max_length=50)
    api_key: Optional[str] = Field(None, min_length=4, max_length=256, description="Optional raw key to test before saving")
    selected_model: Optional[str] = Field(None, max_length=100)
    model: Optional[str] = Field(None, max_length=100, description="Alternative model field from frontend")
    custom_endpoint: Optional[str] = Field(None, max_length=255)


class TestConnectionResponse(BaseModel):
    """Response returned after attempting a test generation."""
    success: bool
    key_valid: bool = False
    status: str = "unknown"
    provider: str
    model: Optional[str] = None
    latency_ms: int = 0
    message: str
    available_models: list = Field(default_factory=list)
    recommended_model: Optional[str] = None
