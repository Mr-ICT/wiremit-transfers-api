import logging
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

import pytest
from fastapi import FastAPI, Header, Query
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.shared.kernel.errors import ErrorCode, Unauthenticated
from app.shared.web.exception_handlers import install_error_handling
from app.shared.web.middleware import AccessLogMiddleware, RequestIdMiddleware
from app.shared.web.pagination import InvalidCursor
from app.shared.web.responses import ok
from app.shared.web.validation import field_errors_from

ENVELOPE_KEYS = ["error", "status", "code", "message", "data", "errors", "meta"]
REQUEST_ID = "test-req-1"


class Status(StrEnum):
    PENDING = "PENDING"
    PAID = "PAID"


class TransferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: UUID = Field(alias="recipientId")
    amount: Annotated[Decimal, Field(ge=10, le=1000, decimal_places=2)]
    note: Annotated[str, Field(min_length=3)] = "abc"
    status: Status = Status.PENDING


def _raise_from_driver(exc: BaseException) -> None:
    """Raise exc from a frame that looks like it belongs to the database driver."""
    namespace: dict[str, Any] = {"__name__": "asyncpg.connect_utils", "exc": exc}
    exec("def connect():\n    raise exc\n", namespace)  # noqa: S102  # test-only fake driver frame
    namespace["connect"]()


def build_app() -> FastAPI:
    """Middleware + install_error_handling + a few routes that provoke each error source."""
    app = FastAPI()

    @app.post("/transfers")
    async def create(body: TransferIn) -> JSONResponse:
        return ok({"amount": str(body.amount)}, message="Done.")

    @app.get("/things")
    async def things(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> JSONResponse:
        return ok({"limit": limit}, message="Done.")

    @app.get("/needs-header")
    async def needs_header(idempotency_key: Annotated[UUID, Header()]) -> JSONResponse:
        return ok(None, message="Done.")

    @app.get("/me")
    async def me() -> JSONResponse:
        raise Unauthenticated

    @app.get("/cursor")
    async def cursor() -> JSONResponse:
        raise InvalidCursor

    failures: dict[str, BaseException] = {
        "operational": OperationalError("SELECT 1", {}, ConnectionRefusedError()),
        "interface": InterfaceError("SELECT 1", {}, Exception("closed")),
        "pool-timeout": PoolTimeoutError("QueuePool limit reached"),
    }

    @app.get("/db/{kind}")
    async def database(kind: str) -> JSONResponse:
        if kind == "driver-refused":
            _raise_from_driver(ConnectionRefusedError("connection refused"))
        if kind == "app-oserror":
            raise FileNotFoundError("not the database")
        raise failures[kind]

    @app.get("/crash")
    async def crash() -> JSONResponse:
        raise RuntimeError("secret internal detail")

    install_error_handling(app)
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIdMiddleware)
    return app


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(build_app(), raise_server_exceptions=False)


def _call(client: TestClient, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    headers = {"X-Request-Id": REQUEST_ID, **kwargs.pop("headers", {})}
    response = client.request(method, path, headers=headers, **kwargs)
    body = response.json()
    assert list(body) == ENVELOPE_KEYS
    assert body["error"] is True
    assert body["data"] is None
    assert body["status"] == response.status_code
    assert body["code"] in set(ErrorCode)
    assert body["message"].endswith(".")
    assert body["meta"]["requestId"] == REQUEST_ID
    assert body["meta"]["docsUrl"] == f"/docs#errors-{body['code'].lower()}"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"] == REQUEST_ID
    body["_headers"] = response.headers
    return body


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/nowhere", 404, "ROUTE_NOT_FOUND"),
        ("DELETE", "/things", 405, "METHOD_NOT_ALLOWED"),
        ("GET", "/me", 401, "UNAUTHENTICATED"),
        ("GET", "/cursor", 400, "INVALID_CURSOR"),
        ("GET", "/db/operational", 503, "SERVICE_UNAVAILABLE"),
        ("GET", "/db/interface", 503, "SERVICE_UNAVAILABLE"),
        ("GET", "/db/pool-timeout", 503, "SERVICE_UNAVAILABLE"),
        ("GET", "/db/driver-refused", 503, "SERVICE_UNAVAILABLE"),
        ("GET", "/db/app-oserror", 500, "INTERNAL_ERROR"),
        ("GET", "/crash", 500, "INTERNAL_ERROR"),
    ],
)
def test_each_error_source_returns_the_envelope(
    client: TestClient, method: str, path: str, status: int, code: str
) -> None:
    body = _call(client, method, path)
    assert (body["status"], body["code"], body["errors"]) == (status, code, [])


def test_wrong_method_keeps_the_allow_header(client: TestClient) -> None:
    assert _call(client, "DELETE", "/things")["_headers"]["allow"] == "GET"


def test_catch_all_logs_the_error_with_request_id_and_hides_it(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR, logger="app.errors"):
        body = _call(client, "GET", "/crash")
    assert "secret" not in str(body)
    assert body["message"] == (
        "Something went wrong on our side. Quote the request id if you contact support."
    )
    record = next(r for r in caplog.records if r.message == "unhandled_error")
    assert record.exc_info is not None
    assert isinstance(record.exc_info[1], RuntimeError)
    assert record.fields["errorType"] == "RuntimeError"  # type: ignore[attr-defined]


def test_catch_all_log_line_carries_the_request_id(client: TestClient) -> None:
    from app.shared.logging import JsonFormatter

    seen: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            seen.append(JsonFormatter().format(record))

    handler = Capture()
    logger = logging.getLogger("app.errors")
    logger.addHandler(handler)
    try:
        _call(client, "GET", "/crash")
    finally:
        logger.removeHandler(handler)
    assert any(f'"requestId": "{REQUEST_ID}"' in line for line in seen)


def test_malformed_json_is_validation_failed(client: TestClient) -> None:
    body = _call(
        client,
        "POST",
        "/transfers",
        content=b'{"amount": ',
        headers={"Content-Type": "application/json"},
    )
    assert (body["status"], body["code"]) == (400, "VALIDATION_FAILED")
    assert body["message"] == "The request body is not valid JSON."
    assert body["errors"] == [
        {
            "field": "body",
            "location": "body",
            "code": "MALFORMED_JSON",
            "message": "The request body is not valid JSON.",
            "context": {},
        }
    ]


def _field_errors(client: TestClient, payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    body = _call(client, "POST", "/transfers", json=payload)
    assert (body["status"], body["code"]) == (400, "VALIDATION_FAILED")
    assert body["message"] == (
        "1 field is invalid."
        if len(body["errors"]) == 1
        else f"{len(body['errors'])} fields are invalid."
    )
    return {error["field"]: error for error in body["errors"]}


VALID = {"recipientId": "b7e4d2a1-0000-4000-8000-000000000001", "amount": "100.00"}


@pytest.mark.parametrize(
    ("payload", "field", "code", "message", "context"),
    [
        ({"amount": "100.00"}, "recipientId", "REQUIRED", "recipientId is required.", {}),
        (
            {**VALID, "recipientId": "nope"},
            "recipientId",
            "INVALID_FORMAT",
            "recipientId must be a UUID.",
            {},
        ),
        (
            {**VALID, "amount": "ten"},
            "amount",
            "INVALID_FORMAT",
            "amount must be a number with up to 2 decimals.",
            {},
        ),
        (
            {**VALID, "amount": "5.00"},
            "amount",
            "OUT_OF_RANGE",
            "amount must be at least 10.",
            {"min": "10"},
        ),
        (
            {**VALID, "amount": "10.001"},
            "amount",
            "TOO_MANY_DECIMALS",
            "amount can have at most 2 decimal places.",
            {"maxDecimals": 2},
        ),
        (
            {**VALID, "note": "x"},
            "note",
            "TOO_SHORT",
            "note must be at least 3 characters.",
            {"min": 3},
        ),
        ({**VALID, "fee": "3.00"}, "fee", "UNKNOWN_FIELD", "fee is not an accepted field.", {}),
        (
            {**VALID, "status": "LOST"},
            "status",
            "INVALID_VALUE",
            "status must be one of PENDING, PAID.",
            {"allowed": ["PENDING", "PAID"]},
        ),
    ],
)
def test_validation_messages_come_from_our_mapping(
    client: TestClient,
    payload: dict[str, Any],
    field: str,
    code: str,
    message: str,
    context: dict[str, Any],
) -> None:
    error = _field_errors(client, payload)[field]
    assert error == {
        "field": field,
        "location": "body",
        "code": code,
        "message": message,
        "context": context,
    }


def test_several_bad_fields_are_counted(client: TestClient) -> None:
    errors = _field_errors(client, {"recipientId": "nope", "amount": "5"})
    assert set(errors) == {"recipientId", "amount"}


def test_query_and_header_errors_report_their_location(client: TestClient) -> None:
    query = _call(client, "GET", "/things", params={"limit": "abc"})["errors"][0]
    assert (query["field"], query["location"], query["code"]) == (
        "limit",
        "query",
        "INVALID_FORMAT",
    )
    assert query["message"] == "limit must be a whole number."

    header = _call(client, "GET", "/needs-header")["errors"][0]
    assert (header["location"], header["code"]) == ("header", "REQUIRED")


def test_body_that_is_not_an_object(client: TestClient) -> None:
    errors = _call(client, "POST", "/transfers", json=[1, 2])["errors"]
    assert errors[0]["field"] == "body"
    assert errors[0]["message"] == "The request body must be a JSON object."


def test_openapi_description_lists_the_catalog() -> None:
    description = build_app().openapi()["info"]["description"]
    for code in ErrorCode:
        assert f'id="errors-{code.lower()}"' in description


def test_custom_out_of_range_error_names_both_limits() -> None:
    [issue] = field_errors_from(
        [
            {
                "type": "out_of_range",
                "loc": ("body", "amount"),
                "msg": "pydantic text",
                "ctx": {"min": "10.00", "max": "1000.00", "currency": "USD"},
            }
        ]
    )
    assert issue.code == "OUT_OF_RANGE"
    assert issue.message == "amount must be between 10.00 and 1000.00 USD."
    assert dict(issue.context) == {"min": "10.00", "max": "1000.00"}
