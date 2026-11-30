"""
MIRA Backend - Speech Recognition API Router
Provides endpoints to transcribe uploaded microphone audio recordings.
"""
import logging
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, status

from app.auth.dependencies import get_current_user
from app.models.user import User
from app.services.speech.whisper_service import (
    get_whisper_service,
    TranscriptionResult,
    WhisperServiceError,
)

logger = logging.getLogger("mira.api.speech")

router = APIRouter(prefix="/speech", tags=["Speech Recognition"])


@router.get(
    "/status",
    summary="Get speech recognition engine status",
)
async def get_speech_status(
    current_user: User = Depends(get_current_user),
):
    """Return Faster-Whisper engine status and configuration."""
    service = get_whisper_service()
    return {
        "engine": "faster-whisper",
        "model_size": service.model_size,
        "device": service.device,
        "compute_type": service.compute_type,
        "is_loaded": service.is_loaded,
        "download_root": str(service.download_root),
    }


@router.post(
    "/transcribe",
    summary="Transcribe uploaded audio file",
)
async def transcribe_audio(
    file: UploadFile = File(..., description="Audio recording file (WAV, WebM, MP3, OGG)"),
    language: Optional[str] = Form(None, description="Optional language hint ('en', 'hi', 'te')"),
    current_user: User = Depends(get_current_user),
):
    """
    Transcribe microphone speech audio using Faster-Whisper.
    Supports English, Hindi, and Telugu with automatic language detection.
    """
    if not file:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No audio file provided in request.",
        )

    try:
        audio_bytes = await file.read()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to read audio payload: {e}",
        )

    if not audio_bytes or len(audio_bytes) < 100:
        return {
            "text": "",
            "language": "en",
            "language_probability": 0.0,
            "duration": 0.0,
            "segments": [],
            "is_empty": True,
        }

    service = get_whisper_service()
    try:
        result: TranscriptionResult = await service.transcribe(
            audio_data=audio_bytes,
            language=language,
        )
        return {
            "text": result.text,
            "language": result.language,
            "language_probability": result.language_probability,
            "duration": result.duration,
            "is_empty": result.is_empty,
            "segments": result.segments,
        }
    except WhisperServiceError as e:
        logger.error(f"Speech transcription failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Speech recognition failed: {e}",
        )
    except Exception as e:
        logger.error(f"Unexpected error during transcription: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal error processing speech audio.",
        )
