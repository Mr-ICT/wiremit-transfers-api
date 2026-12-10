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


def test_pooled_url_turns_off_statement_caches_and_keeps_tls() -> None:
    options = engine.engine_options("postgresql://u:p@ep-x-pooler.eu.aws.neon.tech/db")
    assert options["connect_args"] == {
        "ssl": "require",
        "timeout": 10,
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
    }
    assert options["pool_size"] == 5
    assert options["max_overflow"] == 5
    assert options["pool_pre_ping"] is True
    assert options["pool_recycle"] == 300


def test_direct_url_keeps_caches_and_tls() -> None:
    options = engine.engine_options("postgresql://u:p@ep-x.eu.aws.neon.tech/db")
    assert options["connect_args"] == {"ssl": "require", "timeout": 10}
    assert "pool_size" not in options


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
