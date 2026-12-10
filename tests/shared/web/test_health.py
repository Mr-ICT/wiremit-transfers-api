import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.shared.web import health


class FakeConnection:
    def __init__(self, delay: float = 0, error: Exception | None = None) -> None:
        self.delay, self.error = delay, error
        self.statements: list[str] = []

    async def __aenter__(self) -> "FakeConnection":
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def execute(self, statement: Any) -> None:
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        self.statements.append(str(statement))


class FakeEngine:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    def connect(self) -> FakeConnection:
        return self.connection


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())  # no `with`: the lifespan (settings, real engine) never runs


def use_engine(monkeypatch: pytest.MonkeyPatch, connection: FakeConnection) -> None:
    monkeypatch.setattr(health, "get_engine", lambda: FakeEngine(connection))


def test_healthy_database_gives_exact_ok_body(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = FakeConnection()
    use_engine(monkeypatch, connection)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}  # exact: no envelope keys
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"]  # still passes through the middleware
    assert connection.statements == ["SELECT 1"]


@pytest.mark.parametrize(
    "connection",
    [FakeConnection(error=OSError("connection refused")), FakeConnection(delay=1)],
    ids=["error", "timeout"],
)
def test_unreachable_database_gives_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, connection: FakeConnection
) -> None:
    use_engine(monkeypatch, connection)
    monkeypatch.setattr(health, "HEALTH_DB_TIMEOUT_SECONDS", 0.05)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unreachable"}
    assert response.headers["cache-control"] == "no-store"


def test_no_engine_counts_as_unreachable(client: TestClient) -> None:
    # Outside the lifespan no engine exists; get_engine() raises and health must not crash.
    response = client.get("/health")
    assert response.status_code == 503


def test_create_app_builds_without_database_or_settings() -> None:
    schema = TestClient(create_app()).get("/openapi.json").json()
    assert set(schema["paths"]["/health"]["get"]["responses"]) == {"200", "503"}
