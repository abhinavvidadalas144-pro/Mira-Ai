"""
MIRA - Full System End-to-End Integration Verification Suite
Tests the complete integrated application across all layers:
Auth -> Crypto -> Online AI -> Faster-Whisper -> Piper TTS -> Pipeline -> WebSocket -> User Isolation
"""
import pytest
import io
import wave
import struct
import base64
from unittest.mock import patch, AsyncMock
from starlette.testclient import TestClient

from app.main import app
from app.database.session import get_db
from app.services.speech.whisper_service import TranscriptionResult
from app.services.ai.base_provider import AIResponse


def create_test_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
    """Generate in-memory 16kHz mono 16-bit PCM WAV bytes."""
    num_samples = int(duration_sec * sample_rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        data = struct.pack(f"<{num_samples}h", *([0] * num_samples))
        wav_file.writeframes(data)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def override_db(db_session):
    """Automatically wire test database session into all app dependencies."""
    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_full_system_e2e_flow(async_client):
    """
    Complete end-to-end user lifecycle:
    1. Register user & verify profile
    2. Configure and encrypt personal API key
    3. Verify providers catalog
    4. Speech status & TTS voice catalog
    5. Execute voice turn through complete pipeline
    6. Execute text turn with speech synthesis
    7. Connect WebSocket, exchange ping, test barge-in
    8. User isolation check against second account
    9. Delete conversation
    """
    # 1. Register User
    reg_res = await async_client.post(
        "/api/auth/register",
        json={
            "username": "e2e_hero",
            "email": "e2e_hero@example.com",
            "password": "E2EPassword123!",
            "full_name": "E2E Master User",
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    token = reg_data["access_token"]
    user_id = reg_data["user"]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # Verify Profile
    me_res = await async_client.get("/api/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "e2e_hero"

    # 2. Configure and Encrypt AI Provider API Key
    save_key_res = await async_client.post(
        "/api/ai/config",
        json={
            "provider": "groq",
            "api_key": "gsk_test_mocked_key_for_e2e_verification_123456",
            "selected_model": "llama-3.3-70b-versatile",
        },
        headers=headers,
    )
    assert save_key_res.status_code == 200
    key_data = save_key_res.json()
    assert key_data["provider"] == "groq"
    assert "..." in key_data["key_preview"]

    # 3. Check Providers List
    prov_res = await async_client.get("/api/ai/providers", headers=headers)
    assert prov_res.status_code == 200
    providers = prov_res.json()
    assert any(p["id"] == "groq" for p in providers)
    assert any(p["id"] == "gemini" for p in providers)
    assert any(p["id"] == "openrouter" for p in providers)

    # 4. Check Speech & TTS Catalogs
    speech_res = await async_client.get("/api/speech/status", headers=headers)
    assert speech_res.status_code == 200
    speech_data = speech_res.json()
    assert speech_data["engine"] == "faster-whisper"
    assert speech_data["model_size"] == "base"

    voices_res = await async_client.get("/api/tts/voices", headers=headers)
    assert voices_res.status_code == 200
    voice_ids = [v["id"] for v in voices_res.json()]
    assert "en_US-amy-medium" in voice_ids
    assert "hi_IN-priyamvada-medium" in voice_ids

    # 5. Full Voice Turn Pipeline
    test_wav = create_test_wav_bytes(1.0)
    files = {"file": ("turn.wav", test_wav, "audio/wav")}
    data = {"language": "en"}

    mock_stt = TranscriptionResult(
        text="What are your capabilities, MIRA?",
        language="en",
        language_probability=0.99,
        duration=1.4,
        is_empty=False,
    )
    mock_ai = AIResponse(
        text="I can assist you with tasks, answer questions, and speak with you in English, Hindi, and Telugu.",
        provider="groq",
        model="llama-3.3-70b-versatile",
    )

    with patch("app.services.speech.whisper_service.WhisperService.transcribe", new=AsyncMock(return_value=mock_stt)):
        with patch("app.services.ai.ai_service.AIService.generate_response_for_user", new=AsyncMock(return_value=mock_ai)):
            voice_turn_res = await async_client.post(
                "/api/conversations/voice",
                files=files,
                data=data,
                headers=headers,
            )

    assert voice_turn_res.status_code == 200
    voice_turn_data = voice_turn_res.json()
    assert voice_turn_data["is_empty"] is False
    assert voice_turn_data["user_transcript"] == "What are your capabilities, MIRA?"
    assert "English, Hindi, and Telugu" in voice_turn_data["mira_response_text"]
    assert len(voice_turn_data["mira_audio_base64"]) > 100
    assert voice_turn_data["mira_audio_duration_ms"] > 0
    conv_id = voice_turn_data["conversation_id"]

    # 6. Text Turn in Same Conversation
    mock_ai_2 = AIResponse(
        text="All systems are operating smoothly.",
        provider="groq",
        model="llama-3.3-70b-versatile",
    )

    with patch("app.services.ai.ai_service.AIService.generate_response_for_user", new=AsyncMock(return_value=mock_ai_2)):
        text_turn_res = await async_client.post(
            f"/api/conversations/{conv_id}/messages",
            json={"text": "System status check", "language": "en"},
            headers=headers,
        )

    assert text_turn_res.status_code == 200
    text_data = text_turn_res.json()
    assert text_data["user_text"] == "System status check"
    assert text_data["mira_response_text"] == "All systems are operating smoothly."
    assert len(text_data["mira_audio_base64"]) > 100

    # Verify conversation now has 4 messages (2 user, 2 mira)
    detail_res = await async_client.get(f"/api/conversations/{conv_id}", headers=headers)
    assert detail_res.status_code == 200
    msgs = detail_res.json()["messages"]
    assert len(msgs) == 4

    # 7. WebSocket Session & Barge-in Test
    client = TestClient(app)
    with client.websocket_connect(f"/ws/voice?token={token}") as ws:
        ready = ws.receive_json()
        assert ready["type"] == "session_ready"
        assert ready["user_id"] == user_id

        # Send ping
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"

        # Start turn & barge-in
        ws.send_json({"type": "start_turn", "conversation_id": conv_id})
        status_msg = ws.receive_json()
        assert status_msg["state"] == "listening"

        # Interrupt!
        ws.send_json({"type": "interrupt"})
        int_msg = ws.receive_json()
        assert int_msg["type"] == "interrupted"

    # 8. User Isolation Check: Create User 2
    reg_res_2 = await async_client.post(
        "/api/auth/register",
        json={
            "username": "e2e_intruder",
            "email": "e2e_intruder@example.com",
            "password": "IntruderPassword123!",
        },
    )
    assert reg_res_2.status_code == 201
    headers_2 = {"Authorization": f"Bearer {reg_res_2.json()['access_token']}"}

    # Intruder tries to read User 1's conversation -> 404
    unauth_res = await async_client.get(f"/api/conversations/{conv_id}", headers=headers_2)
    assert unauth_res.status_code == 404

    # Intruder tries to delete User 1's conversation -> 404
    unauth_del = await async_client.delete(f"/api/conversations/{conv_id}", headers=headers_2)
    assert unauth_del.status_code == 404

    # Intruder tries to access User 1's API keys -> gets only own keys (empty)
    keys_2 = await async_client.get("/api/ai/config", headers=headers_2)
    assert keys_2.status_code == 200
    assert len(keys_2.json()) == 0

    # 9. Clean Deletion by Owner
    del_res = await async_client.delete(f"/api/conversations/{conv_id}", headers=headers)
    assert del_res.status_code == 200

    # Verify deleted
    verify_del = await async_client.get(f"/api/conversations/{conv_id}", headers=headers)
    assert verify_del.status_code == 404
