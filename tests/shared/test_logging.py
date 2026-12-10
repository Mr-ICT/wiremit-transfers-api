import json
import logging

import pytest

from app.shared.kernel.request_context import reset_request_id, set_request_id
from app.shared.logging import JsonFormatter, configure_logging


def make_record(message: str, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, message, None, None)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_formats_one_json_object_with_request_id() -> None:
    token = set_request_id("req_abc12345")
    try:
        line = JsonFormatter().format(make_record("hello", fields={"route": "/x", "status": 200}))
    finally:
        reset_request_id(token)
    entry = json.loads(line)
    assert entry["message"] == "hello"
    assert entry["level"] == "INFO"
    assert entry["logger"] == "app.test"
    assert entry["requestId"] == "req_abc12345"
    assert entry["route"] == "/x"
    assert entry["status"] == 200
    assert entry["time"].endswith("+00:00")


def test_request_id_is_null_outside_a_request() -> None:
    entry = json.loads(JsonFormatter().format(make_record("startup")))
    assert entry["requestId"] is None


def test_extra_fields_cannot_overwrite_core_keys() -> None:
    token = set_request_id("req_real0001")
    try:
        record = make_record("real", fields={"message": "fake", "requestId": "spoof", "x": 1})
        entry = json.loads(JsonFormatter().format(record))
    finally:
        reset_request_id(token)
    assert entry["message"] == "real"
    assert entry["requestId"] == "req_real0001"
    assert entry["x"] == 1


def test_configure_logging_writes_json_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        configure_logging()
        logging.getLogger("app.test").info("configured", extra={"fields": {"k": "v"}})
        entry = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
    assert entry["message"] == "configured"
    assert entry["k"] == "v"


def test_includes_exception_text() -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys

        record = make_record("failed")
        record.exc_info = sys.exc_info()
    entry = json.loads(JsonFormatter().format(record))
    assert "RuntimeError: boom" in entry["exception"]
