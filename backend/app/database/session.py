"""
MIRA Backend - Database Session and Initialization
Supports SQLite (local development) and PostgreSQL / Supabase (production) via asyncpg.
"""
from __future__ import annotations

import logging
from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config.settings import get_settings

logger = logging.getLogger("mira.database")


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all models."""


# Engine and session factory (initialized lazily)
_engine: AsyncEngine | None = None
_async_session_factory: async_sessionmaker[AsyncSession] | None = None


def _get_async_url(url: str) -> str:
    """
    Ensure asynchronous driver scheme for SQLite and PostgreSQL:
    - postgresql:// -> postgresql+asyncpg://
    - postgres:// -> postgresql+asyncpg://
    - postgresql+psycopg:// -> postgresql+asyncpg://
    - postgresql+psycopg2:// -> postgresql+asyncpg://
    - sqlite:/// -> sqlite+aiosqlite:///
    - sqlite:// -> sqlite+aiosqlite://
    Also handles sslmode query parameter compatibility for asyncpg.
    """
    url = url.strip()
    if url.startswith("postgresql+psycopg://"):
        url = url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql+psycopg2://"):
        url = url.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://") and not url.startswith("postgresql+asyncpg://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif url.startswith("sqlite:///"):
        url = url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    elif url.startswith("sqlite://") and not url.startswith("sqlite+aiosqlite://"):
        url = url.replace("sqlite://", "sqlite+aiosqlite://", 1)

    # Convert sslmode= to ssl= for asyncpg compatibility
    if "postgresql+asyncpg://" in url and "sslmode=" in url:
        url = url.replace("sslmode=", "ssl=")

    return url


def get_engine() -> AsyncEngine:
    """Get or create the async engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        raw_url = settings.DATABASE_URL
        async_url = _get_async_url(raw_url)
        is_sqlite = async_url.startswith("sqlite")

        engine_kwargs = {
            "echo": settings.DEBUG,
            "future": True,
        }

        if is_sqlite:
            logger.info("Initializing SQLite database engine")
        else:
            logger.info("Initializing PostgreSQL database engine (Supabase/AsyncPG)")
            # Cloud PostgreSQL benefits from pool pre-pinging to reconnect stale connections
            engine_kwargs["pool_pre_ping"] = True
            engine_kwargs["pool_size"] = 10
            engine_kwargs["max_overflow"] = 20

        _engine = create_async_engine(async_url, **engine_kwargs)

        # Apply SQLite-specific PRAGMA settings only when using SQLite
        if is_sqlite:
            @event.listens_for(_engine.sync_engine, "connect")
            def set_sqlite_pragma(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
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


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency: yield an async database session."""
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


async def init_db() -> None:
    """Create all database tables safely without dropping existing data."""
    try:
        engine = get_engine()
        async with engine.begin() as conn:
            # Import all models to ensure registration with Base.metadata
            from app.models import Conversation, Message, User, UserApiKey  # noqa: F401
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables initialized successfully (users, user_api_keys, conversations, messages)")
    except Exception:
        logger.exception("Failed to initialize database tables")
        raise
