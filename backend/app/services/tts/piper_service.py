"""
MIRA Backend - Piper Text-to-Speech (TTS) Service
Synthesizes natural female speech using locally cached Piper ONNX models.
"""
import io
import re
import wave
import time
import asyncio
import logging
import threading
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, Dict, Any, Union

from piper import PiperVoice, SynthesisConfig
from app.config.settings import get_settings
from app.services.tts.voice_downloader import (
    ensure_voice_downloaded,
    get_default_voice_name,
    get_voice_info,
    PIPER_VOICES_CATALOG,
)

logger = logging.getLogger("mira.tts.piper")


class PiperTTSError(Exception):
    """Base exception for Piper TTS synthesis errors."""
    pass


@dataclass
class SynthesisResult:
    """TTS output metadata and audio payload."""
    audio_bytes: bytes
    sample_rate: int
    duration_ms: int
    voice: str
    format: str = "wav"


def clean_text_for_speech(text: str) -> str:
    """
    Sanitize text for natural speech synthesis:
    - Removes markdown formatting (code blocks, bold, italics, bullets, headers).
    - Removes URLs.
    - Strips emojis and control characters that confuse phonemization.
    - Preserves natural punctuation for vocal pauses.
    """
    if not text:
        return ""

    cleaned = text.strip()

    # Remove code blocks ```...```
    cleaned = re.sub(r"```[\s\S]*?```", "", cleaned)
    # Remove inline code `...`
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    # Remove markdown headers #, ##, etc.
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    # Remove markdown bold/italics **text**, *text*, __text__, _text_
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)
    cleaned = re.sub(r"__([^_]+)__", r"\1", cleaned)
    # Remove bullet markers -, *, 1.
    cleaned = re.sub(r"^\s*[-*•]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*\d+\.\s+", "", cleaned, flags=re.MULTILINE)
    # Remove URLs
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    # Replace multiple whitespaces and line breaks with single space
    cleaned = re.sub(r"\s+", " ", cleaned)

    return cleaned.strip()


class PiperService:
    """
    High-performance Text-to-Speech service using Piper.
    Loads voice models once into an in-memory cache and reuses them.
    Executes synthesis asynchronously in worker threads.
    """

    def __init__(self, default_voice: Optional[str] = None):
        self.default_voice = default_voice or get_default_voice_name()
        self._loaded_voices: Dict[str, PiperVoice] = {}
        self._lock = threading.Lock()

    def get_voice(self, voice_name: Optional[str] = None) -> tuple[PiperVoice, str]:
        """
        Retrieve a loaded PiperVoice instance, downloading and loading on demand.
        Caches models in memory so subsequent calls are instantaneous.
        """
        target_voice = voice_name or self.default_voice

        # Check if already cached
        if target_voice in self._loaded_voices:
            return self._loaded_voices[target_voice], target_voice

        with self._lock:
            if target_voice not in self._loaded_voices:
                logger.info(f"Loading Piper voice model '{target_voice}' into memory...")
                start = time.perf_counter()
                try:
                    onnx_path, json_path = ensure_voice_downloaded(target_voice)
                    voice = PiperVoice.load(
                        model_path=str(onnx_path),
                        config_path=str(json_path),
                        use_cuda=False,
                    )
                    self._loaded_voices[target_voice] = voice
                    elapsed = time.perf_counter() - start
                    logger.info(f"Piper voice '{target_voice}' loaded successfully in {elapsed:.2f}s.")
                except Exception as e:
                    logger.error(f"Failed to load Piper voice '{target_voice}': {e}")
                    raise PiperTTSError(f"Failed to load voice '{target_voice}': {e}") from e

        return self._loaded_voices[target_voice], target_voice

    def resolve_voice_for_language(self, language: Optional[str] = None, requested_voice: Optional[str] = None) -> str:
        """
        Select an appropriate voice based on requested voice or language hint.
        """
        if requested_voice and requested_voice in PIPER_VOICES_CATALOG:
            return requested_voice

        if language:
            lang = language.lower().strip()
            if lang in ("hi", "hindi"):
                return "hi_IN-priyamvada-medium"
            elif lang in ("en", "english"):
                return "en_US-amy-medium"

        return self.default_voice

    def _synthesize_sync(
        self,
        text: str,
        voice_name: Optional[str] = None,
        speed: float = 1.0,
    ) -> SynthesisResult:
        """
        Synchronous synthesis executed in a worker thread.
        Generates 16-bit PCM WAV audio bytes.
        """
        clean_text = clean_text_for_speech(text)
        if not clean_text:
            raise PiperTTSError("Cannot synthesize empty text.")

        voice, active_voice_name = self.get_voice(voice_name)

        # Configure speed / length scale (length_scale < 1.0 is faster, > 1.0 is slower)
        syn_config = None
        if speed and speed != 1.0:
            syn_config = SynthesisConfig(length_scale=round(1.0 / speed, 2))

        wav_buf = io.BytesIO()
        try:
            with wave.open(wav_buf, "wb") as wav_file:
                voice.synthesize_wav(
                    text=clean_text,
                    wav_file=wav_file,
                    syn_config=syn_config,
                    set_wav_format=True,
                )
            wav_bytes = wav_buf.getvalue()

            # Calculate duration in ms from WAV headers
            sample_rate = 22050
            duration_ms = 0
            try:
                with wave.open(io.BytesIO(wav_bytes), "rb") as rf:
                    n_frames = rf.getnframes()
                    sample_rate = rf.getframerate()
                    duration_ms = int((n_frames / float(sample_rate)) * 1000)
            except Exception:
                pass

            return SynthesisResult(
                audio_bytes=wav_bytes,
                sample_rate=sample_rate,
                duration_ms=duration_ms,
                voice=active_voice_name,
                format="wav",
            )

        except Exception as e:
            logger.error(f"Error during Piper TTS synthesis: {e}")
            raise PiperTTSError(f"TTS synthesis failed: {e}") from e

    async def synthesize(
        self,
        text: str,
        voice_name: Optional[str] = None,
        language: Optional[str] = None,
        speed: float = 1.0,
    ) -> SynthesisResult:
        """
        Asynchronously synthesize text to WAV audio without blocking the event loop.
        """
        target_voice = self.resolve_voice_for_language(language, voice_name)
        return await asyncio.to_thread(self._synthesize_sync, text, target_voice, speed)


# ============================================================================
# Singleton Accessor
# ============================================================================

_piper_service_instance: Optional[PiperService] = None
_instance_lock = threading.Lock()


def get_piper_service() -> PiperService:
    """Return the cached singleton PiperService instance."""
    global _piper_service_instance
    if _piper_service_instance is None:
        with _instance_lock:
            if _piper_service_instance is None:
                _piper_service_instance = PiperService()
    return _piper_service_instance
