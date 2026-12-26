"""Asynchronous SQLAlchemy database setup."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""


engine: AsyncEngine = create_async_engine(
    settings.async_database_url,
    pool_pre_ping=True,
)

async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

# Compatibility-friendly names for application modules that use session factories.
AsyncSessionLocal = async_session_factory
SessionLocal = async_session_factory


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield a database session for the lifetime of a FastAPI request."""
    async with async_session_factory() as session:
        yield session


async def dispose_database() -> None:
    """Dispose of database connections during application shutdown."""
    await engine.dispose()
