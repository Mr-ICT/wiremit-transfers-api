import asyncio

import pytest
from sqlalchemy import Column, Integer, Table, UniqueConstraint

from app.shared.db import engine
from app.shared.db.base import Base


def test_init_creates_engine_and_factory_without_connecting() -> None:
    created = engine.init_engine("postgresql+asyncpg://u:p@localhost:1/none")
    try:
        assert engine.get_engine() is created
        assert engine.get_session_factory().kw["expire_on_commit"] is False
    finally:
        asyncio.run(engine.dispose_engine())


def test_engine_options_small_pool_with_connect_timeout() -> None:
    options = engine.engine_options({"ssl": "require"})
    assert options == {
        "pool_size": 5,
        "max_overflow": 5,
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "connect_args": {"ssl": "require", "timeout": 10},
    }


def test_init_passes_pooler_and_tls_args_to_the_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_create(url: str, **kwargs: object) -> object:
        captured.update(kwargs, url=url)
        return object()

    monkeypatch.setattr(engine, "create_async_engine", fake_create)
    monkeypatch.setattr(engine, "_engine", None)
    monkeypatch.setattr(engine, "_session_factory", None)
    engine.init_engine("postgresql://u:p@pooler.example/db?sslmode=require", pooler=True)
    assert captured["url"] == "postgresql+asyncpg://u:p@pooler.example/db"
    assert captured["connect_args"] == {
        "ssl": "require",
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
        "timeout": 10,
    }


def test_second_init_is_refused() -> None:
    engine.init_engine("postgresql+asyncpg://u:p@localhost:1/none")
    try:
        with pytest.raises(RuntimeError, match="already initialised"):
            engine.init_engine("postgresql+asyncpg://u:p@localhost:1/none")
    finally:
        asyncio.run(engine.dispose_engine())


def test_dispose_clears_engine_and_factory() -> None:
    engine.init_engine("postgresql+asyncpg://u:p@localhost:1/none")
    asyncio.run(engine.dispose_engine())
    with pytest.raises(RuntimeError, match="not initialised"):
        engine.get_engine()
    with pytest.raises(RuntimeError, match="not initialised"):
        engine.get_session_factory()


def test_base_metadata_uses_naming_convention() -> None:
    table = Table(
        "naming_probe",
        Base.metadata,
        Column("id", Integer, primary_key=True),
        Column("code", Integer),
        UniqueConstraint("code"),
    )
    try:
        names = {c.name for c in table.constraints}
        assert names == {"pk_naming_probe", "uq_naming_probe_code"}
    finally:
        Base.metadata.remove(table)


class _FlakyConnection:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.attempts = 0

    async def __aenter__(self) -> "_FlakyConnection":
        self.attempts += 1
        if self.attempts <= self.failures:
            raise OSError("connection refused")
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def execute(self, statement: object) -> None:
        return None


class _FakeEngine:
    def __init__(self, connection: _FlakyConnection) -> None:
        self.connection = connection

    def connect(self) -> _FlakyConnection:
        return self.connection


def test_wait_for_database_retries_until_reachable() -> None:
    connection = _FlakyConnection(failures=2)
    fake = _FakeEngine(connection)
    asyncio.run(engine.wait_for_database(fake, timeout=5, interval=0.01))  # type: ignore[arg-type]
    assert connection.attempts == 3


def test_wait_for_database_gives_up_after_timeout() -> None:
    connection = _FlakyConnection(failures=10_000)
    fake = _FakeEngine(connection)
    with pytest.raises(OSError):
        asyncio.run(engine.wait_for_database(fake, timeout=0.1, interval=0.02))  # type: ignore[arg-type]
    assert connection.attempts > 1
