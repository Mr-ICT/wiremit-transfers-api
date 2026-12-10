"""Tests for POST /transfers — validation and auth checks that don't need a database."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.main import create_app
from app.shared.web.auth import AuthenticatedCustomer, _check_revocation
from tests.support.envelope import EnvelopeClient, envelope_client

CUSTOMER_ID = uuid4()
FAKE_CUSTOMER = AuthenticatedCustomer(
    id=CUSTOMER_ID, jti=uuid4(), expires_at=datetime.now(UTC),
)


@pytest.fixture(scope="module")
def client() -> EnvelopeClient:
    app = create_app()
    app.dependency_overrides[_check_revocation] = lambda: FAKE_CUSTOMER
    return envelope_client(app)


def _transfer_body(**overrides) -> dict:
    base = {
        "customerId": str(CUSTOMER_ID),
        "recipientId": str(uuid4()),
        "amount": "100.00",
    }
    base.update(overrides)
    return base


class TestMissingIdempotencyKey:
    def test_no_header_gives_400(self, client: EnvelopeClient) -> None:
        r = client.post("/transfers", json=_transfer_body())
        assert r.status_code == 400
        body = r.json()
        assert body["code"] == "IDEMPOTENCY_KEY_REQUIRED"
        assert body["error"] is True
        assert body["data"] is None


class TestForbiddenCustomerId:
    def test_wrong_customer_id_gives_403(self, client: EnvelopeClient) -> None:
        other_id = str(uuid4())
        r = client.post(
            "/transfers",
            json=_transfer_body(customerId=other_id),
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert r.status_code == 403
        assert r.json()["code"] == "FORBIDDEN"


class TestValidationErrors:
    def test_missing_amount(self, client: EnvelopeClient) -> None:
        body = _transfer_body()
        del body["amount"]
        r = client.post(
            "/transfers", json=body, headers={"Idempotency-Key": str(uuid4())}
        )
        assert r.status_code == 400
        assert r.json()["code"] == "VALIDATION_FAILED"
        assert any(e["field"] == "amount" for e in r.json()["errors"])

    def test_amount_below_minimum(self, client: EnvelopeClient) -> None:
        r = client.post(
            "/transfers",
            json=_transfer_body(amount="5.00"),
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert r.status_code == 400
        body = r.json()
        assert body["code"] == "VALIDATION_FAILED"
        assert any(e["field"] == "amount" for e in body["errors"])

    def test_amount_above_maximum(self, client: EnvelopeClient) -> None:
        r = client.post(
            "/transfers",
            json=_transfer_body(amount="1500.00"),
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert r.status_code == 400
        assert r.json()["code"] == "VALIDATION_FAILED"

    def test_invalid_uuid_recipient(self, client: EnvelopeClient) -> None:
        r = client.post(
            "/transfers",
            json=_transfer_body(recipientId="not-a-uuid"),
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert r.status_code == 400
        assert r.json()["code"] == "VALIDATION_FAILED"


class TestTransferRequiresAuth:
    def test_no_token_gives_401(self) -> None:
        app = create_app()
        c = envelope_client(app)
        r = c.post(
            "/transfers",
            json=_transfer_body(),
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert r.status_code == 401
        assert r.json()["code"] == "UNAUTHENTICATED"
