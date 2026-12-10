"""@transactional against a real PostgreSQL database named by TEST_DATABASE_URL.

Skipped when TEST_DATABASE_URL is not set. Refuses to run against the runtime DATABASE_URL.
"""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.shared.config import Settings
from app.shared.db import engine
from app.shared.db.transaction import current_session, transactional


def _test_database_url() -> str | None:
    try:
        settings = Settings()  # type: ignore[call-arg]
    except Exception:  # no usable .env or environment: nothing to connect to
        return None
    url = settings.test_database_url.get_secret_value() if settings.test_database_url else None
    if url and url == settings.database_url.get_secret_value():
        pytest.fail("TEST_DATABASE_URL must not be the runtime DATABASE_URL")
    return url


TEST_URL = _test_database_url()
pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(TEST_URL is None, reason="TEST_DATABASE_URL not set"),
]


def run[T](coro_factory) -> T:  # type: ignore[no-untyped-def]
    """Init the engine and run one coroutine in a fresh event loop (asyncpg is loop-bound)."""

    async def main() -> T:
        engine.init_engine(TEST_URL)  # type: ignore[arg-type]  # direct URL: no pooler
        try:
            return await coro_factory()
        finally:
            await engine.dispose_engine()

    return asyncio.run(main())


@transactional
async def select_one() -> int:
    return (await current_session().execute(text("SELECT 1"))).scalar_one()


@transactional(read_only=True)
async def write_in_read_only() -> None:
    await current_session().execute(text("CREATE TABLE read_only_probe (id int)"))


@transactional
async def create_then_fail() -> None:
    await current_session().execute(text("CREATE TABLE rollback_probe (id int)"))
    raise RuntimeError("abort")


@transactional(read_only=True)
async def table_exists(name: str) -> bool:
    found = await current_session().execute(text("SELECT to_regclass(:name)"), {"name": name})
    return found.scalar_one() is not None


def test_round_trip() -> None:
    assert run(select_one) == 1


def test_read_only_transaction_refuses_writes() -> None:
    with pytest.raises(DBAPIError, match="read-only transaction"):
        run(write_in_read_only)


def test_exception_rolls_back_the_transaction() -> None:
    with pytest.raises(RuntimeError, match="abort"):
        run(create_then_fail)
    assert run(lambda: table_exists("rollback_probe")) is False
