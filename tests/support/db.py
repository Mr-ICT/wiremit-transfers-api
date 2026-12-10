"""Database test helpers: an engine on DATABASE_URL with each test in a rolled-back transaction.

Requires APP_ENV=test. Follows the existing pattern: synchronous tests with asyncio.run().
The engine is initialised once per module; each test gets a session wrapped in a rolled-back
transaction.
"""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.shared.config import AppEnv, Settings, asyncpg_connection
from app.shared.db import engine as engine_module


def _resolve_test_url() -> str | None:
    try:
        settings = Settings()  # type: ignore[call-arg]
    except Exception:
        return None
    if settings.app_env != AppEnv.TEST:
        return None
    return settings.database_url.get_secret_value()


TEST_URL = _resolve_test_url()


def run_in_test_db[T](coro_factory: Callable[[], Any]) -> T:
    """Init engine, run one coroutine that gets a rolled-back session, then dispose.

    The session factory is replaced so @transactional and current_session() work inside the test.
    """

    async def main() -> T:
        if TEST_URL is None:
            pytest.skip("APP_ENV is not 'test' or DATABASE_URL not set")
        sa_url, connect_args = asyncpg_connection(TEST_URL)
        eng = create_async_engine(sa_url, connect_args=connect_args | {"timeout": 10})
        conn = await eng.connect()
        txn = await conn.begin()
        factory = async_sessionmaker(
            bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint",
        )
        old_factory = engine_module._session_factory
        engine_module._session_factory = factory
        try:
            return await coro_factory()
        finally:
            engine_module._session_factory = old_factory
            await txn.rollback()
            await conn.close()
            await eng.dispose()

    return asyncio.run(main())
