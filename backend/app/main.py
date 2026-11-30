"""
MIRA Backend - FastAPI Application Entry Point
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.settings import get_settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("mira")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    settings = get_settings()
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"Debug mode: {settings.DEBUG}")

    # Startup: initialize database, load models, etc.
    from app.database.session import init_db
    await init_db()
    logger.info("Database initialized")

    yield

    # Shutdown: cleanup resources
    logger.info(f"Shutting down {settings.APP_NAME}")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="MIRA - Intelligent Voice Assistant API",
        docs_url="/api/docs" if settings.DEBUG else None,
        redoc_url="/api/redoc" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # CORS
    origins = [origin.strip() for origin in settings.CORS_ORIGINS.split(",")]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Health check
    @app.get("/api/health")
    async def health_check():
        return {
            "status": "healthy",
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
        }

    # Register routers
    from app.api.auth import router as auth_router
    from app.api.ai import router as ai_router
    from app.api.speech import router as speech_router
    from app.api.tts import router as tts_router
    from app.api.conversations import router as conversations_router
    from app.websocket.voice_ws import router as voice_ws_router

    app.include_router(auth_router, prefix="/api")
    app.include_router(ai_router, prefix="/api")
    app.include_router(speech_router, prefix="/api")
    app.include_router(tts_router, prefix="/api")
    app.include_router(conversations_router, prefix="/api")
    app.include_router(voice_ws_router)

    return app


app = create_app()
