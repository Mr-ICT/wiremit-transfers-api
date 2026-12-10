from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from httpx import Response

from app.shared.web.exception_handlers import install_error_handling
from app.shared.web.middleware import (
    MAX_BODY_BYTES,
    AccessLogMiddleware,
    BodySizeLimitMiddleware,
    RequestIdMiddleware,
)
from app.shared.web.responses import ok

ENVELOPE_KEYS = ["error", "status", "code", "message", "data", "errors", "meta"]


@pytest.fixture(scope="module")
def client() -> TestClient:
    app = FastAPI()

    @app.post("/echo")
    async def echo(request: Request) -> JSONResponse:
        return ok({"size": len(await request.body())}, message="Done.")

    install_error_handling(app)
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(RequestIdMiddleware)
    return TestClient(app)


def _assert_too_large(response: Response) -> None:
    body: dict[str, Any] = response.json()
    assert list(body) == ENVELOPE_KEYS
    assert (response.status_code, body["status"], body["code"]) == (413, 413, "PAYLOAD_TOO_LARGE")
    assert body["meta"]["requestId"] == "big-1"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"] == "big-1"


def test_limit_is_16_kb() -> None:
    assert MAX_BODY_BYTES == 16 * 1024


def test_body_at_the_limit_reaches_the_route(client: TestClient) -> None:
    response = client.post("/echo", content=b"x" * MAX_BODY_BYTES)
    assert response.status_code == 200
    assert response.json()["data"] == {"size": MAX_BODY_BYTES}


def test_declared_oversized_body_is_refused(client: TestClient) -> None:
    response = client.post(
        "/echo", content=b"x" * (MAX_BODY_BYTES + 1), headers={"X-Request-Id": "big-1"}
    )
    _assert_too_large(response)


def test_chunked_oversized_body_is_refused(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        for _ in range(5):
            yield b"x" * 4096

    response = client.post("/echo", content=chunks(), headers={"X-Request-Id": "big-1"})
    assert "content-length" not in response.request.headers
    _assert_too_large(response)
