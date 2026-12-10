import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from httpx import Response

from app.shared.web.envelope import ApiListResponse, ApiResponse, CamelModel, UtcDateTime
from app.shared.web.middleware import RequestIdMiddleware
from app.shared.web.pagination import CursorPage, decode_cursor
from app.shared.web.responses import created, ok, page, replayed

WHEN = datetime(2026, 12, 9, 10, 15, tzinfo=UTC)
ITEM_ID = UUID("8f1c2d9e-4b7a-4c1e-9a3f-2d5e6b7c8a90")
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class Thing(CamelModel):
    id: UUID
    created_at: UtcDateTime


THING = Thing(id=ITEM_ID, created_at=WHEN)


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()

    @app.get("/ok")
    async def get_ok() -> JSONResponse:
        return ok(THING, message="Thing returned.")

    @app.get("/ok-null")
    async def get_ok_null() -> JSONResponse:
        return ok(None, message="Nothing here.")

    @app.post("/created")
    async def post_created() -> JSONResponse:
        return created(THING, message="Thing created.", location=f"/things/{ITEM_ID}")

    @app.post("/replayed")
    async def post_replayed() -> JSONResponse:
        return replayed(THING, message="Thing already created.")

    @app.get("/page")
    async def get_page() -> JSONResponse:
        rows = [Thing(id=ITEM_ID, created_at=WHEN - timedelta(minutes=i)) for i in range(3)]
        result = CursorPage.from_rows(rows, limit=2, position=lambda t: (t.created_at, t.id))
        return page(result, message="2 things returned.")

    app.add_middleware(RequestIdMiddleware)
    return TestClient(app)


def _assert_envelope(response: Response) -> dict[str, object]:
    body = response.json()
    assert body["status"] == response.status_code
    assert body["error"] is False
    assert body["errors"] == []
    assert body["meta"]["requestId"] == response.headers["x-request-id"]
    assert TIMESTAMP.fullmatch(body["meta"]["timestamp"])
    assert response.headers["cache-control"] == "no-store"
    return body


def test_ok(client: TestClient) -> None:
    response = client.get("/ok")
    body = _assert_envelope(response)
    assert response.status_code == 200
    assert list(body) == ["error", "status", "code", "message", "data", "errors", "meta"]
    assert body["code"] == "OK"
    assert body["message"] == "Thing returned."
    assert body["data"] == {"id": str(ITEM_ID), "createdAt": "2026-12-09T10:15:00Z"}
    assert "location" not in response.headers
    assert "idempotent-replayed" not in response.headers
    ApiResponse[Thing].model_validate(body)


def test_ok_sends_null_data_explicitly(client: TestClient) -> None:
    body = _assert_envelope(client.get("/ok-null"))
    assert "data" in body
    assert body["data"] is None


def test_created_sets_201_and_location(client: TestClient) -> None:
    response = client.post("/created")
    body = _assert_envelope(response)
    assert response.status_code == 201
    assert body["code"] == "CREATED"
    assert response.headers["location"] == f"/things/{ITEM_ID}"


def test_replayed_is_200_with_replay_header(client: TestClient) -> None:
    response = client.post("/replayed")
    body = _assert_envelope(response)
    assert response.status_code == 200
    assert body["code"] == "REPLAYED"
    assert response.headers["idempotent-replayed"] == "true"
    assert "location" not in response.headers


def test_page_adds_pagination(client: TestClient) -> None:
    response = client.get("/page")
    body = _assert_envelope(response)
    assert list(body) == [
        "error",
        "status",
        "code",
        "message",
        "data",
        "pagination",
        "errors",
        "meta",
    ]
    assert len(body["data"]) == 2
    pagination = body["pagination"]
    assert {k: pagination[k] for k in ("limit", "count", "hasMore")} == {
        "limit": 2,
        "count": 2,
        "hasMore": True,
    }
    assert decode_cursor(pagination["nextCursor"]).created_at == WHEN - timedelta(minutes=1)
    ApiListResponse[Thing].model_validate(body)


def test_request_id_from_client_is_used_in_meta(client: TestClient) -> None:
    response = client.get("/ok", headers={"X-Request-Id": "client-123"})
    assert response.json()["meta"]["requestId"] == "client-123"


def test_helpers_work_outside_a_request() -> None:
    response = ok({"a": 1}, message="Fine.")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.body.startswith(b'{"error":false,"status":200,"code":"OK"')
