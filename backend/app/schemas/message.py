"""
MIRA Backend - Message Schemas
"""
from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, Field, ConfigDict

SenderType = Literal["user", "mira"]


class MessageBase(BaseModel):
    """Base message attributes."""
    sender: SenderType
    text: str = Field(..., min_length=1)
    language: Optional[str] = Field(None, max_length=10)


class MessageCreate(MessageBase):
    """Schema for adding a message to a conversation."""
    audio_path: Optional[str] = Field(None, max_length=512)
    duration_ms: Optional[int] = Field(None, ge=0)


class MessageResponse(BaseModel):
    """Public message response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    sender: str
    text: str
    language: Optional[str] = None
    audio_path: Optional[str] = None
    duration_ms: Optional[int] = None
    created_at: datetime
