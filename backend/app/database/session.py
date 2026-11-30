"""
MIRA Backend - Database Session and Initialization
"""
import logging
import sqlite3
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from app.config.settings import get_settings

logger = logging.getLogger("mira.database")


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all models."""
    pass


# Engine and session factory (initialized lazily)
_engine = None
_async_session_factory = None


def _get_async_url(url: str) -> str:
    """Convert sqlite:/// URL to sqlite+aiosqlite:/// for async support."""
    if url.startswith("sqlite:///"):
        return url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    return url


def get_engine():
    """Get or create the async engine with foreign keys enabled."""
    global _engine
    if _engine is None:
        settings = get_settings()
        async_url = _get_async_url(settings.DATABASE_URL)
        _engine = create_async_engine(
            async_url,
            echo=settings.DEBUG,
            future=True,
        )

        # Enable SQLite foreign key enforcement
        @event.listens_for(_engine.sync_engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return _engine


def get_session_factory():
    """Get or create the async session factory."""
    global _async_session_factory
    if _async_session_factory is None:
        engine = get_engine()
        _async_session_factory = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _async_session_factory


async def get_db() -> AsyncSession:
    """Dependency: yield a database session."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Create all database tables."""
    engine = get_engine()
    async with engine.begin() as conn:
        # Import all models to ensure registration with Base.metadata
        from app.models import User, UserApiKey, Conversation, Message  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables initialized successfully")
