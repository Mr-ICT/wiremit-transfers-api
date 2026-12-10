"""The async engine and session factory, created once at start-up and disposed at shutdown."""

from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.shared.config import asyncpg_connection

CONNECT_TIMEOUT_SECONDS = 10  # serverless databases can take a few seconds to wake

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def engine_options(connect_args: dict[str, Any]) -> dict[str, Any]:
    """A small pool with liveness checks; works for a direct server or a pooler in front."""
    return {
        "pool_size": 5,
        "max_overflow": 5,
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "connect_args": connect_args | {"timeout": CONNECT_TIMEOUT_SECONDS},
    }


def init_engine(database_url: str, *, pooler: bool = False, **overrides: Any) -> AsyncEngine:
    """Create the engine and session factory. Called by an entry point's start-up code."""
    global _engine, _session_factory
    if _engine is not None:
        raise RuntimeError("Database engine already initialised; call dispose_engine() first")
    url, connect_args = asyncpg_connection(database_url, pooler=pooler)
    _engine = create_async_engine(url, **(engine_options(connect_args) | overrides))
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_engine() -> AsyncEngine:
    if _engine is None:
        raise RuntimeError("Database engine not initialised; call init_engine() at start-up")
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        raise RuntimeError("Database engine not initialised; call init_engine() at start-up")
    return _session_factory


def set_session_factory(factory: async_sessionmaker[AsyncSession] | None) -> None:
    """Replace the session factory, e.g. with one bound to a test's outer transaction."""
    global _session_factory
    _session_factory = factory


async def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None
