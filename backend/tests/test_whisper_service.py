"""
Automated unit tests for Faster-Whisper Speech Recognition Service and API Endpoints
"""
import pytest
import wave
import struct
import io
from unittest.mock import patch, MagicMock

from app.services.speech.whisper_service import (
    WhisperService,
    TranscriptionResult,
    get_whisper_service,
)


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


# ============================================================================
# 1. Service Unit Tests
# ============================================================================

def test_whisper_service_properties():
    """Verify default Whisper configuration is optimized for laptop CPU INT8."""
    service = WhisperService()
    assert service.model_size == "base"
    assert service.device == "cpu"
    assert service.compute_type == "int8"
    assert "whisper_models" in str(service.download_root)


@pytest.mark.asyncio
async def test_whisper_empty_and_truncated_audio():
    """Empty or truncated audio payloads should return clean empty result without crash."""
    service = WhisperService()

    res_empty = await service.transcribe(b"")
    assert res_empty.is_empty is True
    assert res_empty.text == ""

    res_short = await service.transcribe(b"short")
    assert res_short.is_empty is True
    assert res_short.text == ""


@pytest.mark.asyncio
async def test_whisper_mocked_transcription_multilingual():
    """Verify transcription parsing for English, Hindi, and Telugu responses."""
    service = WhisperService()

    # Mock segment object
    class MockSegment:
        def __init__(self, id, start, end, text):
            self.id = id
            self.start = start
            self.end = end
            self.text = text
            self.avg_logprob = -0.2
            self.no_speech_prob = 0.05

    class MockInfo:
        def __init__(self, language, language_probability, duration):
            self.language = language
            self.language_probability = language_probability
            self.duration = duration

    # 1. English
    mock_segments_en = [MockSegment(1, 0.0, 1.5, "Hello MIRA")]
    mock_info_en = MockInfo("en", 0.98, 1.5)

    with patch.object(service, "load_model") as mock_load:
        mock_model = MagicMock()
        mock_model.transcribe.return_value = (mock_segments_en, mock_info_en)
        mock_load.return_value = mock_model

        res_en = await service.transcribe(b"dummy_audio_bytes_1234567890" * 10)
        assert res_en.text == "Hello MIRA"
        assert res_en.language == "en"
        assert res_en.is_empty is False
        assert len(res_en.segments) == 1

    # 2. Hindi
    mock_segments_hi = [MockSegment(1, 0.0, 2.0, "नमस्ते मीरा")]
    mock_info_hi = MockInfo("hi", 0.95, 2.0)

    with patch.object(service, "load_model") as mock_load:
        mock_model = MagicMock()
        mock_model.transcribe.return_value = (mock_segments_hi, mock_info_hi)
        mock_load.return_value = mock_model

        res_hi = await service.transcribe(b"dummy_audio_bytes_1234567890" * 10, language="hi")
        assert res_hi.text == "नमस्ते मीरा"
        assert res_hi.language == "hi"

    # 3. Telugu
    mock_segments_te = [MockSegment(1, 0.0, 2.0, "నమస్కారం మీరా")]
    mock_info_te = MockInfo("te", 0.94, 2.0)

    with patch.object(service, "load_model") as mock_load:
        mock_model = MagicMock()
        mock_model.transcribe.return_value = (mock_segments_te, mock_info_te)
        mock_load.return_value = mock_model

        res_te = await service.transcribe(b"dummy_audio_bytes_1234567890" * 10, language="te")
        assert res_te.text == "నమస్కారం మీరా"
        assert res_te.language == "te"


@pytest.mark.asyncio
async def test_whisper_real_silence_vad():
    """Verify live Faster-Whisper VAD filter returns empty string on real silence WAV."""
    service = get_whisper_service()
    silence_wav = create_silence_wav_bytes(duration_sec=1.0)

    res = await service.transcribe(silence_wav)
    assert res.is_empty is True
    assert res.text == ""


# ============================================================================
# 2. API Endpoint Tests (/api/speech/...)
# ============================================================================

@pytest.mark.asyncio
async def test_speech_api_status_endpoint(async_client):
    """GET /api/speech/status returns engine parameters."""
    reg = await async_client.post(
        "/api/auth/register",
        json={"email": "speech_user@example.com", "username": "speech_user", "password": "Password123!"},
    )
    token = reg.json()["access_token"]

    res = await async_client.get(
        "/api/speech/status",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["engine"] == "faster-whisper"
    assert data["model_size"] == "base"
    assert data["compute_type"] == "int8"
    assert data["device"] == "cpu"


@pytest.mark.asyncio
async def test_speech_api_transcribe_silence(async_client):
    """POST /api/speech/transcribe with silence audio returns clean empty transcript."""
    reg = await async_client.post(
        "/api/auth/register",
        json={"email": "stt_user@example.com", "username": "stt_user", "password": "Password123!"},
    )
    token = reg.json()["access_token"]

    silence_bytes = create_silence_wav_bytes(duration_sec=1.0)
    files = {"file": ("test_silence.wav", silence_bytes, "audio/wav")}

    res = await async_client.post(
        "/api/speech/transcribe",
        headers={"Authorization": f"Bearer {token}"},
        files=files,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_empty"] is True
    assert data["text"] == ""


@pytest.mark.asyncio
async def test_speech_api_unauthenticated_rejection(async_client):
    """Unauthenticated requests to /api/speech/transcribe must be rejected with 401."""
    silence_bytes = create_silence_wav_bytes(duration_sec=0.5)
    files = {"file": ("audio.wav", silence_bytes, "audio/wav")}

    res = await async_client.post("/api/speech/transcribe", files=files)
    assert res.status_code == 401
