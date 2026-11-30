"""
MIRA Backend - Conversation Schemas
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict

from app.schemas.message import MessageResponse


class ConversationBase(BaseModel):
    """Base conversation attributes."""
    title: str = Field(default="New Conversation", max_length=200)
    language: str = Field(default="en", max_length=10)


class ConversationCreate(BaseModel):
    """Schema for initiating a new conversation."""
    title: Optional[str] = Field("New Conversation", max_length=200)
    language: Optional[str] = Field("en", max_length=10)


class ConversationUpdate(BaseModel):
    """Schema for updating a conversation title or language."""
    title: Optional[str] = Field(None, max_length=200)
    language: Optional[str] = Field(None, max_length=10)


class ConversationResponse(BaseModel):
    """Summary conversation response schema (for list views)."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    title: str
    language: str
    created_at: datetime
    updated_at: datetime
    message_count: Optional[int] = 0


class ConversationDetailResponse(ConversationResponse):
    """Detailed conversation response including all messages."""
    messages: List[MessageResponse] = []


class VoiceTurnResponse(BaseModel):
    """API response model for a complete voice turn."""
    conversation_id: str
    conversation_title: str
    user_transcript: str
    user_language: str
    mira_response_text: str
    mira_audio_base64: str
    mira_audio_duration_ms: int
    mira_voice: str
    user_message_id: str
    mira_message_id: str
    ai_provider: str
    ai_model: str
    is_empty: bool = False


class TextTurnRequest(BaseModel):
    """API request model for a text turn in a conversation."""
    text: str = Field(..., min_length=1, max_length=5000)
    language: Optional[str] = Field("en", max_length=10)
    provider: Optional[str] = Field(None, max_length=50)
    voice: Optional[str] = Field(None, max_length=100)
    speed: Optional[float] = Field(1.0, ge=0.5, le=2.0)


class TextTurnResponse(BaseModel):
    """API response model for a text turn."""
    conversation_id: str
    conversation_title: str
    user_text: str
    mira_response_text: str
    mira_audio_base64: str
    mira_audio_duration_ms: int
    mira_voice: str
    user_message_id: str
    mira_message_id: str
    ai_provider: str
    ai_model: str

