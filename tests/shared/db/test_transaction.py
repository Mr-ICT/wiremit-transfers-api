import asyncio
from collections.abc import Iterator

import pytest

from app.shared.db import engine
from app.shared.db.transaction import current_session, in_transaction, transactional
from tests.shared.db.fakes import FakeSessionFactory


@pytest.fixture
def factory() -> Iterator[FakeSessionFactory]:
    fake = FakeSessionFactory()
    engine.set_session_factory(fake)  # type: ignore[arg-type]
    yield fake
    engine.set_session_factory(None)


class Service:
    @transactional
    async def write(self) -> object:
        return current_session()

    @transactional
    async def fail(self) -> None:
        current_session()
        raise ValueError("boom")

    @transactional(read_only=True)
    async def read(self) -> object:
        return current_session()

    @transactional
    async def outer_calls_inner(self) -> tuple[object, object]:
        return current_session(), await self.write()

    @transactional
    async def outer_with_failing_inner(self) -> None:
        await self.fail()


def test_commits_on_return_and_exposes_the_session(factory: FakeSessionFactory) -> None:
    session = asyncio.run(Service().write())
    [only] = factory.sessions
    assert session is only
    assert only.outcome == "commit"
    assert only.closed


def test_rolls_back_on_exception(factory: FakeSessionFactory) -> None:
    with pytest.raises(ValueError, match="boom"):
        asyncio.run(Service().fail())
    assert factory.sessions[0].outcome == "rollback"


def test_nested_call_joins_the_outer_transaction(factory: FakeSessionFactory) -> None:
    outer, inner = asyncio.run(Service().outer_calls_inner())
    assert outer is inner
    assert len(factory.sessions) == 1


def test_failing_inner_call_rolls_back_the_outer_transaction(factory: FakeSessionFactory) -> None:
    with pytest.raises(ValueError):
        asyncio.run(Service().outer_with_failing_inner())
    [only] = factory.sessions
    assert only.outcome == "rollback"


def test_read_only_sets_the_transaction_read_only_first(factory: FakeSessionFactory) -> None:
    asyncio.run(Service().read())
    assert factory.sessions[0].statements == ["SET TRANSACTION READ ONLY"]


def test_write_transaction_runs_no_extra_statement(factory: FakeSessionFactory) -> None:
    asyncio.run(Service().write())
    assert factory.sessions[0].statements == []


def test_session_is_cleared_after_the_call(factory: FakeSessionFactory) -> None:
    asyncio.run(Service().write())
    assert not in_transaction()
    with pytest.raises(RuntimeError, match="outside a @transactional"):
        current_session()


def test_concurrent_calls_get_separate_sessions(factory: FakeSessionFactory) -> None:
    async def both() -> list[object]:
        return list(await asyncio.gather(Service().write(), Service().write()))

    first, second = asyncio.run(both())
    assert first is not second
    assert len(factory.sessions) == 2


def test_fails_clearly_when_engine_not_initialised() -> None:
    engine.set_session_factory(None)
    with pytest.raises(RuntimeError, match="not initialised"):
        asyncio.run(Service().write())
