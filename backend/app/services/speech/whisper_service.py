"""
MIRA Backend - Faster-Whisper Speech-to-Text Service
Optimized for local CPU INT8 execution with multilingual support (English, Hindi, Telugu).
"""
import os
import io
import time
import shutil
import asyncio
import logging
import tempfile
import threading
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Union

from faster_whisper import WhisperModel
from app.config.settings import get_settings

logger = logging.getLogger("mira.speech.whisper")


@dataclass
class TranscriptionResult:
    """Normalized speech-to-text result."""
    text: str
    language: str
    language_probability: float
    duration: float
    segments: List[Dict[str, Any]] = field(default_factory=list)
    is_empty: bool = False


class WhisperServiceError(Exception):
    """Base exception for Whisper transcription errors."""
    pass


class WhisperService:
    """
    Manages the Faster-Whisper model lifecycle and audio transcription.
    Implements CPU INT8 quantization and asynchronous thread execution to avoid event-loop blocking.
    """

    def __init__(
        self,
        model_size: Optional[str] = None,
        device: Optional[str] = None,
        compute_type: Optional[str] = None,
        download_root: Optional[str] = None,
    ):
        settings = get_settings()
        self.model_size = model_size or settings.WHISPER_MODEL_SIZE
        self.device = device or settings.WHISPER_DEVICE
        self.compute_type = compute_type or settings.WHISPER_COMPUTE_TYPE
        self.download_root = Path(download_root or settings.WHISPER_MODELS_DIR)

        # Ensure model directory exists
        self.download_root.mkdir(parents=True, exist_ok=True)

        self._model: Optional[WhisperModel] = None
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        """Check if the Whisper model is currently loaded in memory."""
        return self._model is not None

    def load_model(self) -> WhisperModel:
        """
        Load the Faster-Whisper model once and reuse it.
        Thread-safe singleton loader.
        """
        if self._model is None:
            with self._lock:
                if self._model is None:
                    logger.info(
                        f"Loading Faster-Whisper model '{self.model_size}' "
                        f"[device={self.device}, compute_type={self.compute_type}, download_root={self.download_root}]"
                    )
                    start_time = time.perf_counter()
                    try:
                        self._model = WhisperModel(
                            model_size_or_path=self.model_size,
                            device=self.device,
                            compute_type=self.compute_type,
                            download_root=str(self.download_root),
                            cpu_threads=4,
                        )
                        elapsed = time.perf_counter() - start_time
                        logger.info(f"Faster-Whisper model '{self.model_size}' loaded successfully in {elapsed:.2f}s.")
                    except Exception as e:
                        logger.error(f"Failed to load Faster-Whisper model: {e}")
                        raise WhisperServiceError(f"Failed to load Whisper model '{self.model_size}': {e}") from e
        return self._model

    def change_model(self, model_size: str):
        """
        Switch model size (e.g., from 'base' to 'small') at runtime.
        """
        with self._lock:
            if self.model_size != model_size:
                logger.info(f"Switching Whisper model from '{self.model_size}' to '{model_size}'")
                self.model_size = model_size
                self._model = None
                self.load_model()

    def _transcribe_sync(
        self,
        audio_path: str,
        language: Optional[str] = None,
        task: str = "transcribe",
    ) -> TranscriptionResult:
        """
        Synchronous transcription executed in a worker thread.
        Uses Voice Activity Detection (VAD) filter to suppress silence and background noise.
        """
        model = self.load_model()

        # Map language hint (e.g. 'hindi' -> 'hi', 'telugu' -> 'te')
        norm_lang = None
        if language:
            l = language.lower().strip()
            if l in ("hi", "hindi"):
                norm_lang = "hi"
            elif l in ("te", "telugu"):
                norm_lang = "te"
            elif l in ("en", "english"):
                norm_lang = "en"
            else:
                norm_lang = l

        try:
            segments, info = model.transcribe(
                audio_path,
                language=norm_lang,
                task=task,
                beam_size=5,
                best_of=5,
                vad_filter=True,
                vad_parameters=dict(
                    min_silence_duration_ms=500,
                    speech_pad_ms=200,
                ),
            )

            collected_segments = []
            text_parts = []
            for segment in segments:
                text_parts.append(segment.text.strip())
                collected_segments.append({
                    "id": segment.id,
                    "start": round(segment.start, 2),
                    "end": round(segment.end, 2),
                    "text": segment.text.strip(),
                    "avg_logprob": round(segment.avg_logprob, 3),
                    "no_speech_prob": round(segment.no_speech_prob, 3),
                })

            full_text = " ".join(text_parts).strip()
            is_empty = len(full_text) == 0

            return TranscriptionResult(
                text=full_text,
                language=info.language,
                language_probability=round(info.language_probability, 3),
                duration=round(info.duration, 2),
                segments=collected_segments,
                is_empty=is_empty,
            )

        except Exception as e:
            logger.error(f"Error during audio transcription: {e}")
            raise WhisperServiceError(f"Transcription failed: {e}") from e

    async def transcribe(
        self,
        audio_data: Union[bytes, str, Path, io.BytesIO],
        language: Optional[str] = None,
        task: str = "transcribe",
    ) -> TranscriptionResult:
        """
        Asynchronously transcribe audio without blocking the FastAPI event loop.
        Accepts:
          - Audio bytes (WAV, WebM, MP3, OGG)
          - File path string or Path
          - io.BytesIO stream
        """
        # If input is already an existing file on disk
        if isinstance(audio_data, (str, Path)) and os.path.isfile(str(audio_data)):
            file_path = str(audio_data)
            return await asyncio.to_thread(self._transcribe_sync, file_path, language, task)

        # If input is binary bytes or stream, write to temporary file for audio decoding
        raw_bytes = audio_data.getvalue() if isinstance(audio_data, io.BytesIO) else audio_data

        if not raw_bytes or len(raw_bytes) < 100:
            logger.warning("Empty or truncated audio payload received.")
            return TranscriptionResult(
                text="",
                language="en",
                language_probability=0.0,
                duration=0.0,
                segments=[],
                is_empty=True,
            )

        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".audio")
        temp_path = temp_file.name

        try:
            temp_file.write(raw_bytes)
            temp_file.flush()
            temp_file.close()

            return await asyncio.to_thread(self._transcribe_sync, temp_path, language, task)

        finally:
            # Clean up temporary file
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except Exception as e:
                    logger.warning(f"Failed to remove temp audio file {temp_path}: {e}")


# ============================================================================
# Singleton Accessor
# ============================================================================

_whisper_service_instance: Optional[WhisperService] = None
_instance_lock = threading.Lock()


def get_whisper_service() -> WhisperService:
    """Return the cached singleton WhisperService instance."""
    global _whisper_service_instance
    if _whisper_service_instance is None:
        with _instance_lock:
            if _whisper_service_instance is None:
                _whisper_service_instance = WhisperService()
    return _whisper_service_instance
