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
