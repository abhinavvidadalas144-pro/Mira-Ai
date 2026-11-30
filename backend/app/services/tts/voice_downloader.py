"""
MIRA Backend - Piper Voice Models Downloader and Catalog
Manages downloading and local caching of Piper ONNX models and configuration files.
"""
import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional
import httpx

from app.config.settings import get_settings

logger = logging.getLogger("mira.tts.downloader")

PIPER_VOICES_CATALOG: Dict[str, Dict[str, Any]] = {
    "en_US-amy-medium": {
        "id": "en_US-amy-medium",
        "name": "Amy (English, US)",
        "language": "en",
        "gender": "female",
        "quality": "medium",
        "sample_rate": 22050,
        "onnx_url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx",
        "json_url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx.json",
        "is_default": True,
    },
    "hi_IN-priyamvada-medium": {
        "id": "hi_IN-priyamvada-medium",
        "name": "Priyamvada (Hindi, IN)",
        "language": "hi",
        "gender": "female",
        "quality": "medium",
        "sample_rate": 22050,
        "onnx_url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx",
        "json_url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx.json",
        "is_default": False,
    },
}


def get_voice_info(voice_name: str) -> Optional[Dict[str, Any]]:
    """Return voice metadata from catalog."""
    return PIPER_VOICES_CATALOG.get(voice_name)


def get_default_voice_name() -> str:
    """Return default voice name from settings or catalog."""
    settings = get_settings()
    return settings.PIPER_DEFAULT_VOICE or "en_US-amy-medium"


def ensure_voice_downloaded(voice_name: str, target_dir: Optional[Path] = None) -> tuple[Path, Path]:
    """
    Ensure the requested voice model (.onnx) and configuration (.onnx.json) exist locally.
    Downloads them if missing.
    Returns (onnx_path, json_path).
    """
    settings = get_settings()
    voices_dir = Path(target_dir or settings.PIPER_VOICES_DIR)
    voices_dir.mkdir(parents=True, exist_ok=True)

    voice_info = get_voice_info(voice_name)
    if not voice_info:
        raise ValueError(f"Unknown voice '{voice_name}'. Available: {list(PIPER_VOICES_CATALOG.keys())}")

    onnx_file = voices_dir / f"{voice_name}.onnx"
    json_file = voices_dir / f"{voice_name}.onnx.json"

    # 1. Download JSON config if missing
    if not json_file.exists() or json_file.stat().st_size < 100:
        logger.info(f"Downloading Piper voice config for '{voice_name}'...")
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            resp = client.get(voice_info["json_url"])
            resp.raise_for_status()
            # Validate JSON
            json.loads(resp.text)
            json_file.write_text(resp.text, encoding="utf-8")
        logger.info(f"Voice config saved to {json_file}")

    # 2. Download ONNX model if missing
    if not onnx_file.exists() or onnx_file.stat().st_size < 10000:
        logger.info(f"Downloading Piper voice model '{voice_name}' (~60MB)... This may take a minute.")
        with httpx.Client(timeout=180.0, follow_redirects=True) as client:
            with client.stream("GET", voice_info["onnx_url"]) as response:
                response.raise_for_status()
                with open(onnx_file, "wb") as f:
                    for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                        f.write(chunk)
        logger.info(f"Voice model saved to {onnx_file} ({onnx_file.stat().st_size} bytes)")

    return onnx_file, json_file
