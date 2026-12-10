import logging
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.shared.kernel.request_context import get_request_id
from app.shared.web.middleware import AccessLogMiddleware, RequestIdMiddleware

GENERATED_ID = re.compile(r"^req_[A-Za-z0-9]{8}$")


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()

    @app.get("/items/{item_id}")
    async def item(item_id: str) -> dict[str, str | None]:
        return {"seenRequestId": get_request_id()}

    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIdMiddleware)
    return TestClient(app)


def test_generates_request_id_when_absent(client: TestClient) -> None:
    response = client.get("/items/1")
    request_id = response.headers["x-request-id"]
    assert GENERATED_ID.fullmatch(request_id)
    assert response.json()["seenRequestId"] == request_id


def test_echoes_valid_incoming_request_id(client: TestClient) -> None:
    response = client.get("/items/1", headers={"X-Request-Id": "client-abc.123_X"})
    assert response.headers["x-request-id"] == "client-abc.123_X"
    assert response.json()["seenRequestId"] == "client-abc.123_X"


@pytest.mark.parametrize("bad", ["has space", "x" * 65, "new\tline", "semi;colon"])
def test_replaces_unsafe_incoming_request_id(client: TestClient, bad: str) -> None:
    response = client.get("/items/1", headers={"X-Request-Id": bad})
    assert GENERATED_ID.fullmatch(response.headers["x-request-id"])


def test_each_request_gets_its_own_id(client: TestClient) -> None:
    first = client.get("/items/1").headers["x-request-id"]
    second = client.get("/items/1").headers["x-request-id"]
    assert first != second


def test_request_id_is_cleared_after_request(client: TestClient) -> None:
    client.get("/items/1")
    assert get_request_id() is None


def test_access_log_has_route_template_status_and_duration(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.access"):
        response = client.get("/items/secret-value?email=a@b.c")
    [record] = [r for r in caplog.records if r.name == "app.access"]
    fields = record.fields  # type: ignore[attr-defined]
    assert fields["method"] == "GET"
    assert fields["route"] == "/items/{item_id}"
    assert fields["status"] == response.status_code == 200
    assert fields["durationMs"] >= 0
    # Only the template is logged: no path values, no query string.
    assert "secret-value" not in str(fields)
    assert "a@b.c" not in str(fields)


def test_access_log_for_unknown_route(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.access"):
        client.get("/nope")
    [record] = [r for r in caplog.records if r.name == "app.access"]
    assert record.fields["status"] == 404  # type: ignore[attr-defined]
    assert record.fields["route"] is None  # type: ignore[attr-defined]
