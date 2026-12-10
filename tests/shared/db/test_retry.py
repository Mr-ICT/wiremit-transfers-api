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


def test_backoff_doubles_with_jitter(
    no_sleep: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    jitter_calls: list[tuple[float, float]] = []

    def fake_uniform(low: float, high: float) -> float:
        jitter_calls.append((low, high))
        return high / 2

    monkeypatch.setattr(retry.random, "uniform", fake_uniform)
    _, operation = failing(2, db_error("40001"))
    asyncio.run(operation())  # type: ignore[operator]
    assert jitter_calls == [(0, 0.05), (0, 0.10)]
    assert no_sleep == pytest.approx([0.075, 0.15])


def test_detects_the_real_asyncpg_serialization_error() -> None:
    import asyncpg
    from sqlalchemy.dialects.postgresql.asyncpg import AsyncAdapt_asyncpg_dbapi

    driver_error = asyncpg.exceptions.SerializationError("could not serialize access")
    # SQLAlchemy's adapter copies the driver's sqlstate onto the error it raises.
    adapted = AsyncAdapt_asyncpg_dbapi.Error("x", driver_error)  # type: ignore[call-arg]
    assert adapted.sqlstate == "40001"
    assert is_retryable(OperationalError("UPDATE ...", {}, adapted))


def test_logs_each_retry_and_the_give_up(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    _, operation = failing(99, db_error("40P01"))
    with caplog.at_level(logging.INFO, logger="app.retry"), pytest.raises(ServiceUnavailable):
        asyncio.run(operation())  # type: ignore[operator]
    logged = [
        (r.getMessage(), r.fields["attempt"], r.fields["sqlstate"])  # type: ignore[attr-defined]
        for r in caplog.records
    ]
    assert logged == [("retry", 1, "40P01"), ("retry", 2, "40P01"), ("retry_gave_up", 3, "40P01")]


def test_bare_decorator_use_fails_clearly() -> None:
    with pytest.raises(TypeError, match="retry_on_conflict\\(\\)"):

        @retry_on_conflict  # type: ignore[arg-type]
        async def operation() -> None: ...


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
