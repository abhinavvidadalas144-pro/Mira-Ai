"""
Automated unit tests for Pydantic schemas and validation
"""
import pytest
from pydantic import ValidationError
from datetime import datetime, timezone

from app.schemas.user import UserCreate, UserUpdate, UserResponse
from app.schemas.api_key import ApiKeyCreate, ApiKeyResponse
from app.schemas.conversation import ConversationCreate, ConversationResponse
from app.schemas.message import MessageCreate, MessageResponse


def test_user_create_validation():
    """Verify UserCreate schema validation rules."""
    # Valid user
    u = UserCreate(email="test@example.com", username="testuser", password="securepassword123")
    assert u.email == "test@example.com"
    assert u.username == "testuser"

    # Password too short
    with pytest.raises(ValidationError):
        UserCreate(email="test@example.com", username="testuser", password="123")

    # Invalid email
    with pytest.raises(ValidationError):
        UserCreate(email="not-an-email", username="testuser", password="securepassword123")

    # Invalid username format
    with pytest.raises(ValidationError):
        UserCreate(email="test@example.com", username="user with spaces!", password="securepassword123")


def test_user_response_excludes_password():
    """UserResponse schema must never include password or hashed_password."""
    now = datetime.now(timezone.utc)
    res = UserResponse(
        id="user-123",
        email="user@test.com",
        username="user1",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    dump = res.model_dump()
    assert "password" not in dump
    assert "hashed_password" not in dump
    assert dump["username"] == "user1"


def test_api_key_create_and_response():
    """ApiKeyResponse must strictly provide key_preview and exclude raw keys."""
    now = datetime.now(timezone.utc)
    create_schema = ApiKeyCreate(
        provider="groq",
        api_key="gsk_realuserkey12345678",
        selected_model="llama-3.3-70b-versatile",
    )
    assert create_schema.provider == "groq"

    response_schema = ApiKeyResponse(
        id="key-123",
        provider="groq",
        selected_model="llama-3.3-70b-versatile",
        is_active=True,
        key_preview="gsk_...5678",
        created_at=now,
        updated_at=now,
    )
    dump = response_schema.model_dump()
    assert "api_key" not in dump
    assert "encrypted_key" not in dump
    assert dump["key_preview"] == "gsk_...5678"


def test_conversation_and_message_schemas():
    """Verify conversation and message schemas."""
    now = datetime.now(timezone.utc)
    c = ConversationCreate(title="Test voice chat", language="en")
    assert c.title == "Test voice chat"
    assert c.language == "en"

    m = MessageCreate(sender="user", text="Hello MIRA", language="en")
    assert m.sender == "user"
    assert m.text == "Hello MIRA"

    # Invalid sender type
    with pytest.raises(ValidationError):
        MessageCreate(sender="unknown_bot", text="Invalid sender")
