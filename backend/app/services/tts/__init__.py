"""
MIRA Backend - Text-to-Speech Package
"""
from app.services.tts.piper_service import (
    PiperService,
    SynthesisResult,
    PiperTTSError,
    get_piper_service,
    clean_text_for_speech,
)
from app.services.tts.voice_downloader import (
    ensure_voice_downloaded,
    get_default_voice_name,
    get_voice_info,
    PIPER_VOICES_CATALOG,
)

__all__ = [
    "PiperService",
    "SynthesisResult",
    "PiperTTSError",
    "get_piper_service",
    "clean_text_for_speech",
    "ensure_voice_downloaded",
    "get_default_voice_name",
    "get_voice_info",
    "PIPER_VOICES_CATALOG",
]
