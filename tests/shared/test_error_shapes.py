"""Each error source of the consistency table, provoked through the real app (create_app()).

The client checks the envelope on every response (keys, status line == body status, schema);
each test then pins the status and code. Handler details (field messages, logging) are covered
in tests/shared/web/test_exception_handlers.py; this file proves the assembled app wires them.
Token errors (no token, tampered token) are added with the auth module.
"""

from decimal import Decimal
from typing import Annotated, Any

import pytest
from fastapi import APIRouter, Depends, FastAPI, Response
from httpx import Response as HttpxResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import OperationalError

from app.main import create_app
from app.shared.kernel.errors import ErrorCode
from app.shared.web.endpoint import endpoint
from app.shared.web.middleware import MAX_BODY_BYTES
from app.shared.web.responses import ok
from tests.support.envelope import EnvelopeClient, assert_envelope, envelope_client

PROBE_ERRORS = [ErrorCode.SERVICE_UNAVAILABLE]


class ProbeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Annotated[Decimal, Field(ge=10, le=1000, decimal_places=2)]


async def database() -> None:
    """Stands in for the session dependency; overridden below to simulate a database outage."""


async def database_down() -> None:
    raise OperationalError("SELECT 1", {}, ConnectionRefusedError("connection refused"))


def probe_app() -> FastAPI:
    app = create_app()
    router = APIRouter(prefix="/probe")

    @endpoint(router.post, "/body", data=dict, errors=PROBE_ERRORS, summary="Echo a body")
    async def body(payload: ProbeIn) -> Response:
        return ok({"amount": str(payload.amount)}, message="Done.")

    @endpoint(router.get, "/crash", data=dict, errors=[], summary="Crash")
    async def crash() -> Response:
        raise RuntimeError("secret internal detail")

    @endpoint(router.get, "/db", data=dict, errors=PROBE_ERRORS, summary="Use the database")
    async def uses_database(_: Annotated[None, Depends(database)]) -> Response:
        return ok({}, message="Done.")

    app.include_router(router)
    app.dependency_overrides[database] = database_down
    return app


@pytest.fixture(scope="module")
def client() -> EnvelopeClient:
    return envelope_client(probe_app())


def _error(response: HttpxResponse, status: int, code: ErrorCode) -> dict[str, Any]:
    body = assert_envelope(response)
    assert (response.status_code, body["error"], body["code"]) == (status, True, code)
    assert body["data"] is None
    assert body["meta"]["requestId"] == response.headers["x-request-id"]
    return body


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/nowhere", 404, ErrorCode.ROUTE_NOT_FOUND),
        ("DELETE", "/probe/crash", 405, ErrorCode.METHOD_NOT_ALLOWED),
        ("GET", "/probe/crash", 500, ErrorCode.INTERNAL_ERROR),
        ("GET", "/probe/db", 503, ErrorCode.SERVICE_UNAVAILABLE),
    ],
)
def test_routing_crash_and_database_errors(
    client: EnvelopeClient, method: str, path: str, status: int, code: ErrorCode
) -> None:
    body = _error(client.request(method, path), status, code)
    assert body["errors"] == []
    assert "secret" not in str(body)


def test_missing_field(client: EnvelopeClient) -> None:
    body = _error(client.post("/probe/body", json={}), 400, ErrorCode.VALIDATION_FAILED)
    assert [(e["field"], e["code"]) for e in body["errors"]] == [("amount", "REQUIRED")]


def test_malformed_json(client: EnvelopeClient) -> None:
    response = client.post(
        "/probe/body", content=b'{"amount": ', headers={"Content-Type": "application/json"}
    )
    body = _error(response, 400, ErrorCode.VALIDATION_FAILED)
    assert [e["code"] for e in body["errors"]] == ["MALFORMED_JSON"]


def test_oversized_body(client: EnvelopeClient) -> None:
    response = client.post(
        "/probe/body",
        content=b"x" * (MAX_BODY_BYTES + 1),
        headers={"Content-Type": "application/json"},
    )
    assert _error(response, 413, ErrorCode.PAYLOAD_TOO_LARGE)["errors"] == []


def test_success_passes_the_same_checks(client: EnvelopeClient) -> None:
    body = assert_envelope(client.post("/probe/body", json={"amount": "12.50"}))
    assert (body["error"], body["code"], body["data"]) == (False, "OK", {"amount": "12.50"})


def test_the_envelope_check_rejects_a_bare_body() -> None:
    app = FastAPI()

    @app.get("/bare")
    async def bare() -> dict[str, str]:
        return {"detail": "Not Found"}

    with pytest.raises(AssertionError, match="unexpected envelope keys"):
        envelope_client(app).get("/bare")
