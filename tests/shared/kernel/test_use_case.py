import asyncio
import logging

import pytest

from app.shared.kernel.errors import ServiceUnavailable
from app.shared.kernel.use_case import use_case


@use_case("demo.ok")
async def ok(email: str) -> str:
    return "done"


@use_case("demo.error")
async def domain_error(email: str) -> None:
    raise ServiceUnavailable()


@use_case("demo.crash")
async def crash(email: str) -> None:
    raise KeyError("x")


def fields_of(caplog: pytest.LogCaptureFixture) -> dict[str, object]:
    [record] = [r for r in caplog.records if r.name == "app.use_case"]
    return record.fields  # type: ignore[attr-defined, no-any-return]


def test_logs_success(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.use_case"):
        assert asyncio.run(ok("person@example.com")) == "done"
    fields = fields_of(caplog)
    assert fields["useCase"] == "demo.ok"
    assert fields["outcome"] == "ok"
    assert isinstance(fields["durationMs"], float)


def test_logs_error_code_and_reraises(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.use_case"), pytest.raises(ServiceUnavailable):
        asyncio.run(domain_error("person@example.com"))
    fields = fields_of(caplog)
    assert fields["outcome"] == "error"
    assert fields["errorCode"] == "SERVICE_UNAVAILABLE"


def test_logs_crash_type_and_reraises(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.use_case"), pytest.raises(KeyError):
        asyncio.run(crash("person@example.com"))
    fields = fields_of(caplog)
    assert fields["outcome"] == "crash"
    assert fields["errorType"] == "KeyError"


def test_never_logs_arguments(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.use_case"):
        asyncio.run(ok("person@example.com"))
    assert "person@example.com" not in str(fields_of(caplog))
    assert "person@example.com" not in caplog.text


def test_logs_cancellation(caplog: pytest.LogCaptureFixture) -> None:
    @use_case("demo.slow")
    async def slow() -> None:
        await asyncio.sleep(10)

    async def cancel_it() -> None:
        task = asyncio.create_task(slow())
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with caplog.at_level(logging.INFO, logger="app.use_case"):
        asyncio.run(cancel_it())
    assert fields_of(caplog)["outcome"] == "cancelled"
