"""
MIRA Backend - API Routers Package
"""
from app.api.auth import router as auth_router
from app.api.ai import router as ai_router
from app.api.speech import router as speech_router
from app.api.tts import router as tts_router
from app.api.conversations import router as conversations_router

__all__ = [
    "auth_router",
    "ai_router",
    "speech_router",
    "tts_router",
    "conversations_router",
]
