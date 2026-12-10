"""The async engine and session factory, created once at start-up and disposed at shutdown."""

from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.shared.config import is_pooled_url, to_asyncpg_url

CONNECT_TIMEOUT_SECONDS = 10  # serverless computes can take a few seconds to wake

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def engine_options(database_url: str) -> dict[str, Any]:
    """Connection options: TLS always; statement caching off behind a transaction-mode pooler."""
    connect_args: dict[str, Any] = {"ssl": "require", "timeout": CONNECT_TIMEOUT_SECONDS}
    options: dict[str, Any] = {"pool_pre_ping": True, "pool_recycle": 300}
    if is_pooled_url(database_url):
        connect_args |= {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
        options |= {"pool_size": 5, "max_overflow": 5}
    options["connect_args"] = connect_args
    return options


def init_engine(database_url: str, **overrides: Any) -> AsyncEngine:
    """Create the engine and session factory. Called by an entry point's start-up code."""
    global _engine, _session_factory
    options = engine_options(database_url) | overrides
    _engine = create_async_engine(to_asyncpg_url(database_url), **options)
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
