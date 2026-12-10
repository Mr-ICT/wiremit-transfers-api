"""Tests for GET /fees/quote — no database needed, only the fee computation."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.main import create_app
from app.shared.web.auth import AuthenticatedCustomer, _check_revocation
from tests.support.envelope import EnvelopeClient, assert_envelope, envelope_client

FAKE_CUSTOMER = AuthenticatedCustomer(
    id=uuid4(), jti=uuid4(), expires_at=datetime.now(UTC),
)


@pytest.fixture(scope="module")
def client() -> EnvelopeClient:
    app = create_app()
    app.dependency_overrides[_check_revocation] = lambda: FAKE_CUSTOMER
    return envelope_client(app)


class TestFeeQuoteSuccess:
    def test_100_gives_3_percent(self, client: EnvelopeClient) -> None:
        r = client.get("/fees/quote?amount=100.00")
        assert r.status_code == 200
        body = r.json()
        assert body["code"] == "OK"
        assert body["data"] == {
            "amount": "100.00",
            "fee": "3.00",
            "total": "103.00",
            "currency": "USD",
        }

    def test_minimum_fee_applied(self, client: EnvelopeClient) -> None:
        r = client.get("/fees/quote?amount=10.00")
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["fee"] == "2.00"
        assert data["total"] == "12.00"

    def test_1000_max_amount(self, client: EnvelopeClient) -> None:
        r = client.get("/fees/quote?amount=1000.00")
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["fee"] == "30.00"
        assert data["total"] == "1030.00"

    def test_response_has_message(self, client: EnvelopeClient) -> None:
        r = client.get("/fees/quote?amount=50.00")
        assert r.json()["message"] == "Fee quote returned."


class TestFeeQuoteInvalidInput:
    def test_amount_below_minimum(self, client: EnvelopeClient) -> None:
        r = client.get("/fees/quote?amount=9.99")
        assert r.status_code == 400
        body = r.json()
        assert body["code"] == "VALIDATION_FAILED"
        assert body["error"] is True
        assert body["data"] is None
        assert any(e["field"] == "amount" for e in body["errors"])

    def test_amount_above_maximum(self, client: EnvelopeClient) -> None:
        r = client.get("/fees/quote?amount=1000.01")
        assert r.status_code == 400
        assert r.json()["code"] == "VALIDATION_FAILED"

    def test_missing_amount(self, client: EnvelopeClient) -> None:
        r = client.get("/fees/quote")
        assert r.status_code == 400
        assert r.json()["code"] == "VALIDATION_FAILED"

    def test_non_numeric_amount(self, client: EnvelopeClient) -> None:
        r = client.get("/fees/quote?amount=abc")
        assert r.status_code == 400
        assert r.json()["code"] == "VALIDATION_FAILED"


class TestFeeQuoteRequiresAuth:
    def test_no_token_gives_401(self) -> None:
        app = create_app()
        c = envelope_client(app)
        r = c.get("/fees/quote?amount=100.00")
        assert r.status_code == 401
        assert r.json()["code"] == "UNAUTHENTICATED"
