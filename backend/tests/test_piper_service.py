"""
Automated unit tests for Piper TTS Voice Generation Service and Endpoints
"""
import pytest
import io
import wave
import base64

from app.services.tts.piper_service import (
    PiperService,
    SynthesisResult,
    PiperTTSError,
    clean_text_for_speech,
    get_piper_service,
)
from app.services.tts.voice_downloader import PIPER_VOICES_CATALOG


# ============================================================================
# 1. Service Unit Tests
# ============================================================================

def test_clean_text_for_speech():
    """Verify markdown, code fences, bullets, and URLs are cleaned."""
    raw = "```python\nprint(1)\n```\n### Welcome to **MIRA**!\n- Bullet point\nVisit https://example.com/demo."
    cleaned = clean_text_for_speech(raw)
    assert "```" not in cleaned
    assert "print(1)" not in cleaned
    assert "###" not in cleaned
    assert "**" not in cleaned
    assert "https://" not in cleaned
    assert "Welcome to MIRA!" in cleaned
    assert "Bullet point" in cleaned


def test_piper_service_voice_catalog():
    """Verify catalog has female English and Hindi voice entries."""
    assert "en_US-amy-medium" in PIPER_VOICES_CATALOG
    assert "hi_IN-priyamvada-medium" in PIPER_VOICES_CATALOG
    assert PIPER_VOICES_CATALOG["en_US-amy-medium"]["gender"] == "female"


@pytest.mark.asyncio
async def test_piper_empty_text_rejection():
    """Attempting to synthesize empty or whitespace text must raise PiperTTSError."""
    service = get_piper_service()
    with pytest.raises(PiperTTSError):
        await service.synthesize("")

    with pytest.raises(PiperTTSError):
        await service.synthesize("   \n\t  ")


@pytest.mark.asyncio
async def test_piper_english_synthesis():
    """Synthesize English text and verify WAV format and duration."""
    service = get_piper_service()
    res: SynthesisResult = await service.synthesize("Hello from MIRA assistant.", language="en")

    assert res.voice == "en_US-amy-medium"
    assert res.format == "wav"
    assert res.sample_rate == 22050
    assert res.duration_ms > 500
    assert len(res.audio_bytes) > 5000

    # Validate WAV headers
    with wave.open(io.BytesIO(res.audio_bytes), "rb") as wf:
        assert wf.getnchannels() == 1  # Mono
        assert wf.getsampwidth() == 2  # 16-bit
        assert wf.getframerate() == 22050


@pytest.mark.asyncio
async def test_piper_hindi_synthesis():
    """Synthesize Hindi text using Priyamvada female voice."""
    service = get_piper_service()
    res: SynthesisResult = await service.synthesize("नमस्ते, मैं आपकी सहायक हूँ।", language="hi")

    assert res.voice == "hi_IN-priyamvada-medium"
    assert res.duration_ms > 500
    assert len(res.audio_bytes) > 5000


# ============================================================================
# 2. API Endpoint Tests (/api/tts/...)
# ============================================================================

@pytest.mark.asyncio
async def test_tts_api_voices_endpoint(async_client):
    """GET /api/tts/voices returns available voice models."""
    reg = await async_client.post(
        "/api/auth/register",
        json={"email": "tts_user@example.com", "username": "tts_user", "password": "Password123!"},
    )
    token = reg.json()["access_token"]

    res = await async_client.get(
        "/api/tts/voices",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    voices = res.json()
    assert len(voices) >= 2
    ids = [v["id"] for v in voices]
    assert "en_US-amy-medium" in ids
    assert "hi_IN-priyamvada-medium" in ids


@pytest.mark.asyncio
async def test_tts_api_synthesize_stream(async_client):
    """POST /api/tts/synthesize returns direct audio/wav stream."""
    reg = await async_client.post(
        "/api/auth/register",
        json={"email": "tts_stream@example.com", "username": "tts_stream", "password": "Password123!"},
    )
    token = reg.json()["access_token"]

    res = await async_client.post(
        "/api/tts/synthesize",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "MIRA speech test.", "language": "en"},
    )
    assert res.status_code == 200
    assert res.headers["content-type"] == "audio/wav"
    assert "X-Duration-Ms" in res.headers
    assert len(res.content) > 1000


@pytest.mark.asyncio
async def test_tts_api_synthesize_json(async_client):
    """POST /api/tts/synthesize-json returns base64-encoded audio and duration."""
    reg = await async_client.post(
        "/api/auth/register",
        json={"email": "tts_json@example.com", "username": "tts_json", "password": "Password123!"},
    )
    token = reg.json()["access_token"]

    res = await async_client.post(
        "/api/tts/synthesize-json",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "Testing JSON speech output.", "language": "en"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "audio_base64" in data
    assert data["duration_ms"] > 0
    assert data["format"] == "wav"

    decoded = base64.b64decode(data["audio_base64"])
    assert len(decoded) > 1000


@pytest.mark.asyncio
async def test_tts_api_unauthenticated_rejection(async_client):
    """Unauthenticated requests must be rejected with 401."""
    res = await async_client.post("/api/tts/synthesize", json={"text": "Unauthenticated test"})
    assert res.status_code == 401
