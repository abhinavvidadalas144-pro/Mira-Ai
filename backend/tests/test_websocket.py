"""
Automated unit & integration tests for MIRA Real-Time Voice WebSocket and Barge-In (Interruption)
"""
import pytest
import io
import wave
import struct
import base64
from unittest.mock import patch, AsyncMock
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.database.session import get_db
from app.auth.security import create_access_token
from app.models.user import User
from app.database.crud import UserCRUD
from app.schemas.user import UserCreate
from app.services.speech.whisper_service import TranscriptionResult
from app.services.ai.base_provider import AIResponse


def create_silence_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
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


@pytest.fixture(autouse=True)
def override_db(db_session):
    """Automatically override get_db dependency for all websocket tests."""
    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    yield
    app.dependency_overrides.clear()



@pytest.mark.asyncio
async def test_websocket_authentication_failure(db_session):
    """Connecting without a token or with an invalid token must be rejected."""
    client = TestClient(app)

    # 1. No token
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/voice"):
            pass
    assert exc_info.value.code == 1008

    # 2. Invalid token
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/voice?token=invalid.jwt.token"):
            pass
    assert exc_info.value.code == 1008


@pytest.mark.asyncio
async def test_websocket_lifecycle_and_ping_pong(db_session):
    """Authenticated client receives session_ready and can exchange ping/pong keepalives."""
    # Create user in DB
    user = await UserCRUD.create(
        db_session,
        UserCreate(username="wsuser", email="ws@example.com", password="Password123!"),
        hashed_password="dummy_hashed_password",
    )
    await db_session.commit()

    token = create_access_token(user.id)
    client = TestClient(app)

    with client.websocket_connect(f"/ws/voice?token={token}") as ws:
        # Handshake confirmation
        ready_msg = ws.receive_json()
        assert ready_msg["type"] == "session_ready"
        assert ready_msg["user_id"] == user.id

        # Send ping
        ws.send_json({"type": "ping"})
        pong_msg = ws.receive_json()
        assert pong_msg["type"] == "pong"


@pytest.mark.asyncio
async def test_websocket_barge_in_interruption(db_session):
    """Sending 'interrupt' message triggers barge-in event and resets state to idle."""
    user = await UserCRUD.create(
        db_session,
        UserCreate(username="bargeuser", email="barge@example.com", password="Password123!"),
        hashed_password="dummy_hashed_password",
    )
    await db_session.commit()

    token = create_access_token(user.id)
    client = TestClient(app)

    with client.websocket_connect(f"/ws/voice?token={token}") as ws:
        ready = ws.receive_json()
        assert ready["type"] == "session_ready"

        # Start a turn
        ws.send_json({"type": "start_turn", "language": "en"})
        status1 = ws.receive_json()
        assert status1["type"] == "status"
        assert status1["state"] == "listening"

        # User interrupts (barge-in)
        ws.send_json({"type": "interrupt"})

        # Expect interruption confirmation and idle state
        interrupted = ws.receive_json()
        assert interrupted["type"] == "interrupted"

        status2 = ws.receive_json()
        assert status2["type"] == "status"
        assert status2["state"] == "idle"


@pytest.mark.asyncio
async def test_websocket_text_message_turn(db_session):
    """Send text turn over WebSocket and receive AI response + Piper TTS audio."""
    user = await UserCRUD.create(
        db_session,
        UserCreate(username="textwsuser", email="textws@example.com", password="Password123!"),
        hashed_password="dummy_hashed_password",
    )
    await db_session.commit()

    token = create_access_token(user.id)
    client = TestClient(app)

    mock_ai = AIResponse(
        text="I am ready to assist you.",
        provider="groq",
        model="llama-3.3-70b-versatile",
    )

    with patch("app.services.ai.ai_service.AIService.generate_response_for_user", new=AsyncMock(return_value=mock_ai)):
        with client.websocket_connect(f"/ws/voice?token={token}") as ws:
            ws.receive_json()  # session_ready

            ws.send_json({"type": "text_message", "text": "Are you ready?"})

            # 1. Processing state
            msg1 = ws.receive_json()
            assert msg1["type"] == "status"
            assert msg1["state"] == "processing"

            # 2. AI response
            msg2 = ws.receive_json()
            assert msg2["type"] == "ai_response"
            assert msg2["text"] == "I am ready to assist you."

            # 3. Speaking state
            msg3 = ws.receive_json()
            assert msg3["type"] == "status"
            assert msg3["state"] == "speaking"

            # 4. Synthesized audio
            msg4 = ws.receive_json()
            assert msg4["type"] == "audio"
            assert len(msg4["data"]) > 100
            assert msg4["duration_ms"] > 0

            # 5. Turn complete
            msg5 = ws.receive_json()
            assert msg5["type"] == "turn_complete"
            assert msg5["mira_response"] == "I am ready to assist you."

            # 6. Idle state
            msg6 = ws.receive_json()
            assert msg6["type"] == "status"
            assert msg6["state"] == "idle"


@pytest.mark.asyncio
async def test_websocket_voice_turn_flow(db_session):
    """Stream audio chunks over WebSocket, stop turn, and receive full pipeline output."""
    user = await UserCRUD.create(
        db_session,
        UserCreate(username="voicewsuser", email="voicews@example.com", password="Password123!"),
        hashed_password="dummy_hashed_password",
    )
    await db_session.commit()

    token = create_access_token(user.id)
    client = TestClient(app)

    mock_stt = TranscriptionResult(
        text="Hello MIRA",
        language="en",
        language_probability=0.98,
        duration=1.2,
        is_empty=False,
    )
    mock_ai = AIResponse(
        text="Hello! Nice to meet you.",
        provider="google",
        model="gemini-2.0-flash",
    )

    with patch("app.services.speech.whisper_service.WhisperService.transcribe", new=AsyncMock(return_value=mock_stt)):
        with patch("app.services.ai.ai_service.AIService.generate_response_for_user", new=AsyncMock(return_value=mock_ai)):
            with client.websocket_connect(f"/ws/voice?token={token}") as ws:
                ws.receive_json()  # session_ready

                # Start turn
                ws.send_json({"type": "start_turn", "language": "en"})
                s1 = ws.receive_json()
                assert s1["state"] == "listening"

                # Send audio chunk
                silence_chunk = create_silence_wav_bytes(0.5)
                ws.send_bytes(silence_chunk)

                # Stop turn
                ws.send_json({"type": "stop_turn"})

                # 1. Processing state
                m1 = ws.receive_json()
                assert m1["type"] == "status"
                assert m1["state"] == "processing"

                # 2. Transcript
                m2 = ws.receive_json()
                assert m2["type"] == "transcript"
                assert m2["text"] == "Hello MIRA"

                # 3. AI response
                m3 = ws.receive_json()
                assert m3["type"] == "ai_response"
                assert m3["text"] == "Hello! Nice to meet you."

                # 4. Speaking state
                m4 = ws.receive_json()
                assert m4["type"] == "status"
                assert m4["state"] == "speaking"

                # 5. Audio
                m5 = ws.receive_json()
                assert m5["type"] == "audio"
                assert len(m5["data"]) > 100

                # 6. Turn complete
                m6 = ws.receive_json()
                assert m6["type"] == "turn_complete"

                # 7. Idle state
                m7 = ws.receive_json()
                assert m7["type"] == "status"
                assert m7["state"] == "idle"
