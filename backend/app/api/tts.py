"""
MIRA Backend - Text-to-Speech (TTS) API Router
Provides endpoints to synthesize text into audio streams and query voice catalogs.
"""
import base64
import logging
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Response
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.models.user import User
from app.services.tts.piper_service import (
    get_piper_service,
    PiperTTSError,
    SynthesisResult,
)
from app.services.tts.voice_downloader import (
    PIPER_VOICES_CATALOG,
    get_default_voice_name,
)

logger = logging.getLogger("mira.api.tts")

router = APIRouter(prefix="/tts", tags=["Text-to-Speech"])


class SynthesizeRequest(BaseModel):
    """Payload requesting speech synthesis."""
    text: str = Field(..., min_length=1, max_length=2000, description="Text to convert to natural speech")
    voice: Optional[str] = Field(None, max_length=100, description="Optional voice ID override")
    language: Optional[str] = Field(None, max_length=10, description="Optional language hint ('en', 'hi', 'te')")
    speed: Optional[float] = Field(1.0, ge=0.5, le=2.0, description="Speech rate multiplier (1.0 = normal)")


class SynthesizeJsonResponse(BaseModel):
    """JSON response with base64-encoded WAV audio and timing metadata."""
    audio_base64: str
    sample_rate: int
    duration_ms: int
    voice: str
    format: str = "wav"


@router.get(
    "/voices",
    summary="List available voice models",
)
async def list_voices(
    current_user: User = Depends(get_current_user),
):
    """Return available female voice models, sample rates, and default status."""
    service = get_piper_service()
    voices = []
    for voice_id, meta in PIPER_VOICES_CATALOG.items():
        voices.append({
            "id": meta["id"],
            "name": meta["name"],
            "language": meta["language"],
            "gender": meta["gender"],
            "quality": meta["quality"],
            "sample_rate": meta["sample_rate"],
            "is_default": meta["id"] == service.default_voice,
            "is_loaded": voice_id in service._loaded_voices,
        })
    return voices


@router.post(
    "/synthesize",
    summary="Synthesize text to streaming WAV audio",
    responses={
        200: {"content": {"audio/wav": {}}},
    },
)
async def synthesize_audio_stream(
    payload: SynthesizeRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Synthesize text into natural female speech.
    Returns direct audio/wav stream playable by HTML5 Audio elements.
    """
    service = get_piper_service()
    try:
        result: SynthesisResult = await service.synthesize(
            text=payload.text,
            voice_name=payload.voice,
            language=payload.language,
            speed=payload.speed or 1.0,
        )

        headers = {
            "Content-Type": "audio/wav",
            "X-Voice-Used": result.voice,
            "X-Duration-Ms": str(result.duration_ms),
            "X-Sample-Rate": str(result.sample_rate),
        }
        return Response(content=result.audio_bytes, media_type="audio/wav", headers=headers)

    except PiperTTSError as e:
        logger.error(f"TTS synthesis error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Unexpected TTS error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate speech audio.",
        )


@router.post(
    "/synthesize-json",
    response_model=SynthesizeJsonResponse,
    summary="Synthesize text to base64 audio and metadata",
)
async def synthesize_audio_json(
    payload: SynthesizeRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Synthesize text into base64-encoded WAV audio with duration and sample rate metadata.
    """
    service = get_piper_service()
    try:
        result: SynthesisResult = await service.synthesize(
            text=payload.text,
            voice_name=payload.voice,
            language=payload.language,
            speed=payload.speed or 1.0,
        )

        b64_audio = base64.b64encode(result.audio_bytes).decode("utf-8")
        return SynthesizeJsonResponse(
            audio_base64=b64_audio,
            sample_rate=result.sample_rate,
            duration_ms=result.duration_ms,
            voice=result.voice,
            format="wav",
        )

    except PiperTTSError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Unexpected TTS error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate speech audio.",
        )
