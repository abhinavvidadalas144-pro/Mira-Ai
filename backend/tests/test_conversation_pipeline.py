"""
Automated unit & integration tests for MIRA Complete AI Conversation Pipeline & Endpoints
"""
import pytest
import io
import wave
import struct
from unittest.mock import patch, AsyncMock

from app.services.speech.whisper_service import TranscriptionResult
from app.services.ai.base_provider import AIResponse


def create_silence_wav_bytes(duration_sec: float = 1.0, sample_rate: int = 16000) -> bytes:
    """Generate in-memory 16kHz mono 16-bit PCM silence WAV bytes."""
    num_samples = int(duration_sec * sample_rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        data = struct.pack(f"<{num_samples}h", *([0] * num_samples))
        wav_file.writeframes(data)
    return buf.getvalue()


async def get_auth_token_and_user(async_client, username="convuser", email="conv@example.com"):
    """Helper to register and login a test user."""
    reg_resp = await async_client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Conversation Test User",
        },
    )
    assert reg_resp.status_code == 201
    data = reg_resp.json()
    token = data["access_token"]
    user_id = data["user"]["id"]
    return token, user_id


# ============================================================================
# 1. Conversation CRUD & User Isolation Tests
# ============================================================================

@pytest.mark.asyncio
async def test_conversation_crud_and_isolation(async_client):
    """Test full CRUD lifecycle and strict user isolation for conversation endpoints."""
    # Setup User A
    token_a, _ = await get_auth_token_and_user(async_client, "user_a", "usera@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Setup User B
    token_b, _ = await get_auth_token_and_user(async_client, "user_b", "userb@example.com")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A creates a conversation
    create_resp = await async_client.post(
        "/api/conversations",
        json={"title": "Morning Standup", "language": "en"},
        headers=headers_a,
    )
    assert create_resp.status_code == 201
    conv_data = create_resp.json()
    conv_id = conv_data["id"]
    assert conv_data["title"] == "Morning Standup"
    assert conv_data["language"] == "en"

    # User A lists conversations
    list_resp = await async_client.get("/api/conversations", headers=headers_a)
    assert list_resp.status_code == 200
    conversations = list_resp.json()
    assert len(conversations) == 1
    assert conversations[0]["id"] == conv_id

    # User A retrieves detail
    detail_resp = await async_client.get(f"/api/conversations/{conv_id}", headers=headers_a)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["title"] == "Morning Standup"
    assert detail_resp.json()["messages"] == []

    # USER ISOLATION CHECK: User B attempts to access User A's conversation
    unauth_detail = await async_client.get(f"/api/conversations/{conv_id}", headers=headers_b)
    assert unauth_detail.status_code == 404

    # User B attempts to delete User A's conversation
    unauth_delete = await async_client.delete(f"/api/conversations/{conv_id}", headers=headers_b)
    assert unauth_delete.status_code == 404

    # User A deletes conversation
    delete_resp = await async_client.delete(f"/api/conversations/{conv_id}", headers=headers_a)
    assert delete_resp.status_code == 200

    # Verify deleted
    verify_resp = await async_client.get(f"/api/conversations/{conv_id}", headers=headers_a)
    assert verify_resp.status_code == 404


# ============================================================================
# 2. Text Turn Integration Test
# ============================================================================

@pytest.mark.asyncio
async def test_text_turn_processing(async_client):
    """Test text turn endpoint: AI response generated, Piper TTS speech synthesized, and DB persisted."""
    token, _ = await get_auth_token_and_user(async_client, "textuser", "textuser@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Create a conversation
    create_resp = await async_client.post(
        "/api/conversations",
        json={"title": "Text Chat", "language": "en"},
        headers=headers,
    )
    conv_id = create_resp.json()["id"]

    mock_ai_response = AIResponse(
        text="Hello! I am MIRA, your personal voice assistant.",
        provider="groq",
        model="llama-3.3-70b-versatile",
    )

    with patch("app.services.ai.ai_service.AIService.generate_response_for_user", new=AsyncMock(return_value=mock_ai_response)):
        turn_resp = await async_client.post(
            f"/api/conversations/{conv_id}/messages",
            json={"text": "Who are you?", "language": "en"},
            headers=headers,
        )

    assert turn_resp.status_code == 200
    data = turn_resp.json()
    assert data["conversation_id"] == conv_id
    assert data["user_text"] == "Who are you?"
    assert data["mira_response_text"] == "Hello! I am MIRA, your personal voice assistant."
    assert len(data["mira_audio_base64"]) > 100
    assert data["mira_audio_duration_ms"] > 0
    assert data["ai_provider"] == "groq"

    # Check conversation history contains both user and assistant messages
    detail_resp = await async_client.get(f"/api/conversations/{conv_id}", headers=headers)
    assert detail_resp.status_code == 200
    msgs = detail_resp.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["sender"] == "user"
    assert msgs[0]["text"] == "Who are you?"
    assert msgs[1]["sender"] == "mira"
    assert msgs[1]["text"] == "Hello! I am MIRA, your personal voice assistant."


# ============================================================================
# 3. Voice Turn Integration Tests
# ============================================================================

@pytest.mark.asyncio
async def test_voice_turn_silence_handling(async_client):
    """Silent voice payload should return is_empty=True without calling AI or saving DB messages."""
    token, _ = await get_auth_token_and_user(async_client, "voiceuser1", "voice1@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    silence_wav = create_silence_wav_bytes(1.0)
    files = {"file": ("silence.wav", silence_wav, "audio/wav")}

    resp = await async_client.post(
        "/api/conversations/voice",
        files=files,
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_empty"] is True
    assert data["user_transcript"] == ""
    assert data["mira_response_text"] == ""


@pytest.mark.asyncio
async def test_voice_turn_end_to_end_pipeline(async_client):
    """
    Test full end-to-end voice turn:
    User Audio -> Whisper STT -> AIService -> Piper TTS -> Response & DB.
    """
    token, _ = await get_auth_token_and_user(async_client, "voiceuser2", "voice2@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    silence_wav = create_silence_wav_bytes(1.0)
    files = {"file": ("input.wav", silence_wav, "audio/wav")}
    data = {"language": "en"}

    mock_stt = TranscriptionResult(
        text="What is the weather today?",
        language="en",
        language_probability=0.99,
        duration=1.5,
        is_empty=False,
    )
    mock_ai = AIResponse(
        text="The weather is clear and pleasant today.",
        provider="google",
        model="gemini-2.0-flash",
    )

    with patch("app.services.speech.whisper_service.WhisperService.transcribe", new=AsyncMock(return_value=mock_stt)):
        with patch("app.services.ai.ai_service.AIService.generate_response_for_user", new=AsyncMock(return_value=mock_ai)):
            resp = await async_client.post(
                "/api/conversations/voice",
                files=files,
                data=data,
                headers=headers,
            )

    assert resp.status_code == 200
    turn_data = resp.json()
    assert turn_data["is_empty"] is False
    assert turn_data["user_transcript"] == "What is the weather today?"
    assert turn_data["mira_response_text"] == "The weather is clear and pleasant today."
    assert len(turn_data["mira_audio_base64"]) > 100
    assert turn_data["mira_audio_duration_ms"] > 0
    assert turn_data["ai_provider"] == "google"
    assert turn_data["ai_model"] == "gemini-2.0-flash"

    # Verify conversation was automatically created
    conv_id = turn_data["conversation_id"]
    assert conv_id is not None
    detail_resp = await async_client.get(f"/api/conversations/{conv_id}", headers=headers)
    assert detail_resp.status_code == 200
    msgs = detail_resp.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["text"] == "What is the weather today?"
    assert msgs[1]["text"] == "The weather is clear and pleasant today."
