import json
import logging

from app.shared.kernel.request_context import reset_request_id, set_request_id
from app.shared.logging import JsonFormatter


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


def test_includes_exception_text() -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys

        record = make_record("failed")
        record.exc_info = sys.exc_info()
    entry = json.loads(JsonFormatter().format(record))
    assert "RuntimeError: boom" in entry["exception"]
