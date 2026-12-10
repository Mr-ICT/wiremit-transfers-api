import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy.exc import DBAPIError, OperationalError

from app.shared.db import engine, retry
from app.shared.db.retry import TransientConflict, is_retryable, retry_on_conflict
from app.shared.db.transaction import transactional
from app.shared.kernel.errors import ErrorCode, ServiceUnavailable
from tests.shared.db.fakes import FakeSessionFactory


class _PgError(Exception):
    def __init__(self, sqlstate: str) -> None:
        self.sqlstate = sqlstate


def db_error(sqlstate: str) -> DBAPIError:
    return OperationalError("UPDATE ...", {}, _PgError(sqlstate))


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    monkeypatch.setattr(retry.asyncio, "sleep", fake_sleep)
    return delays


@pytest.fixture
def factory() -> Iterator[FakeSessionFactory]:
    fake = FakeSessionFactory()
    engine.set_session_factory(fake)  # type: ignore[arg-type]
    yield fake
    engine.set_session_factory(None)


def failing(times: int, error: Exception) -> tuple[list[int], object]:
    calls: list[int] = []

    @retry_on_conflict(attempts=3)
    async def operation() -> str:
        calls.append(1)
        if len(calls) <= times:
            raise error
        return "done"

    return calls, operation


@pytest.mark.parametrize("sqlstate", ["40001", "40P01"])
def test_retries_serialization_failure_and_deadlock(sqlstate: str) -> None:
    calls, operation = failing(2, db_error(sqlstate))
    assert asyncio.run(operation()) == "done"  # type: ignore[operator]
    assert len(calls) == 3


def test_retries_translated_transient_conflict() -> None:
    calls, operation = failing(1, TransientConflict())
    assert asyncio.run(operation()) == "done"  # type: ignore[operator]
    assert len(calls) == 2


def test_raises_service_unavailable_after_last_attempt() -> None:
    calls, operation = failing(99, db_error("40001"))
    with pytest.raises(ServiceUnavailable) as caught:
        asyncio.run(operation())  # type: ignore[operator]
    assert caught.value.code is ErrorCode.SERVICE_UNAVAILABLE
    assert isinstance(caught.value.__cause__, DBAPIError)
    assert len(calls) == 3


def test_does_not_retry_other_errors() -> None:
    calls, operation = failing(1, db_error("23505"))  # unique_violation
    with pytest.raises(DBAPIError):
        asyncio.run(operation())  # type: ignore[operator]
    assert len(calls) == 1


def test_backoff_doubles_with_jitter(no_sleep: list[float]) -> None:
    _, operation = failing(2, db_error("40001"))
    asyncio.run(operation())  # type: ignore[operator]
    first, second = no_sleep
    assert 0.05 <= first <= 0.10
    assert 0.10 <= second <= 0.20


def test_each_attempt_gets_a_fresh_transaction(factory: FakeSessionFactory) -> None:
    calls: list[int] = []

    @retry_on_conflict(attempts=3)
    @transactional
    async def operation() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise db_error("40001")

    asyncio.run(operation())
    assert [s.outcome for s in factory.sessions] == ["rollback", "commit"]


def test_never_retries_inside_an_outer_transaction(factory: FakeSessionFactory) -> None:
    calls, inner = failing(1, db_error("40001"))

    @transactional
    async def outer() -> None:
        await inner()  # type: ignore[operator]

    with pytest.raises(DBAPIError):
        asyncio.run(outer())
    assert len(calls) == 1


def test_rejects_zero_attempts() -> None:
    with pytest.raises(ValueError):
        retry_on_conflict(attempts=0)


def test_reads_sqlstate_from_the_driver_cause() -> None:
    class Wrapped(Exception):
        pass

    wrapped = Wrapped()
    wrapped.__cause__ = _PgError("40P01")
    assert is_retryable(OperationalError("x", {}, wrapped))
