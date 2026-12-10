"""End-to-end test of the Wiremit Transfers API.

Runs against a live server (default http://localhost:8000). Exercises every
endpoint in a realistic user-flow order, checks domain-specific rules (fees,
holds, idempotency, state machine, monthly summaries), and prints a pass/fail
report.

Usage:
    PYTHONPATH=. python scripts/e2e_test.py [--base-url http://localhost:8000]
"""

from __future__ import annotations

import argparse
import sys
import time
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import httpx

BASE_URL = "http://localhost:8000"


@dataclass
class Result:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class Report:
    results: list[Result] = field(default_factory=list)

    def record(self, name: str, passed: bool, detail: str = "") -> None:
        self.results.append(Result(name, passed, detail))
        status = "PASS" if passed else "FAIL"
        msg = f"  [{status}] {name}"
        if detail:
            msg += f" -- {detail}"
        print(msg)

    def summary(self) -> int:
        total = len(self.results)
        passed = sum(1 for r in self.results if r.passed)
        failed = total - passed
        print(f"\n{'='*60}")
        print(f"  {passed}/{total} passed, {failed} failed")
        if failed:
            print("\n  Failed tests:")
            for r in self.results:
                if not r.passed:
                    print(f"    - {r.name}: {r.detail}")
        print(f"{'='*60}")
        return 0 if failed == 0 else 1


report = Report()


def api(
    method: str,
    path: str,
    *,
    token: str | None = None,
    json: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    expected_status: int | None = None,
) -> httpx.Response:
    hdrs: dict[str, str] = {}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    if headers:
        hdrs.update(headers)
    with httpx.Client(base_url=BASE_URL, timeout=60.0) as client:
        resp = client.request(method, path, json=json, headers=hdrs)
    if expected_status is not None and resp.status_code != expected_status:
        raise AssertionError(
            f"Expected {expected_status}, got {resp.status_code}: {resp.text[:300]}"
        )
    return resp


def test(name: str):
    def decorator(fn):
        def wrapper(*args, **kwargs):
            try:
                fn(*args, **kwargs)
                report.record(name, True)
            except Exception as e:
                report.record(name, False, str(e)[:200])
        wrapper.__name__ = fn.__name__
        return wrapper
    return decorator


# ── 1. Health ────────────────────────────────────────────────

@test("GET /health returns ok")
def test_health():
    r = api("GET", "/health", expected_status=200)
    assert r.json()["status"] == "ok"


# ── 2. Auth ──────────────────────────────────────────────────

ALICE_EMAIL = f"alice-{uuid.uuid4().hex[:8]}@example.com"
ALICE_PASSWORD = "SuperSecure-2026!"
BOB_EMAIL = f"bob-{uuid.uuid4().hex[:8]}@example.com"
BOB_PASSWORD = "BobSecure-2026!!"

tokens: dict[str, str] = {}
customer_ids: dict[str, str] = {}


@test("POST /auth/register - register Alice")
def test_register_alice():
    r = api("POST", "/auth/register", json={
        "fullName": "Alice Tester",
        "email": ALICE_EMAIL,
        "password": ALICE_PASSWORD,
    }, expected_status=201)
    body = r.json()
    assert body["code"] == "CREATED"
    data = body["data"]
    customer_ids["alice"] = data["id"]
    # Register doesn't return a token; login next
    r2 = api("POST", "/auth/login", json={
        "email": ALICE_EMAIL,
        "password": ALICE_PASSWORD,
    }, expected_status=200)
    tokens["alice"] = r2.json()["data"]["accessToken"]


@test("POST /auth/register - register Bob")
def test_register_bob():
    r = api("POST", "/auth/register", json={
        "fullName": "Bob Tester",
        "email": BOB_EMAIL,
        "password": BOB_PASSWORD,
    }, expected_status=201)
    r2 = api("POST", "/auth/login", json={
        "email": BOB_EMAIL,
        "password": BOB_PASSWORD,
    }, expected_status=200)
    tokens["bob"] = r2.json()["data"]["accessToken"]


@test("POST /auth/register - duplicate email returns 409")
def test_register_duplicate():
    r = api("POST", "/auth/register", json={
        "fullName": "Alice Again",
        "email": ALICE_EMAIL,
        "password": ALICE_PASSWORD,
    })
    assert r.status_code == 409, f"Expected 409, got {r.status_code}"
    assert r.json()["code"] == "EMAIL_TAKEN"


@test("POST /auth/login - wrong password returns 401")
def test_login_wrong_password():
    r = api("POST", "/auth/login", json={
        "email": ALICE_EMAIL,
        "password": "wrong-password-123",
    })
    assert r.status_code == 401, f"Expected 401, got {r.status_code}"
    assert r.json()["code"] == "INVALID_CREDENTIALS"


@test("POST /auth/login - nonexistent email returns 401")
def test_login_nonexistent():
    r = api("POST", "/auth/login", json={
        "email": "nobody@example.com",
        "password": "DoesntMatter123!",
    })
    assert r.status_code == 401


@test("POST /auth/login - valid login returns token")
def test_login_alice():
    r = api("POST", "/auth/login", json={
        "email": ALICE_EMAIL,
        "password": ALICE_PASSWORD,
    }, expected_status=200)
    body = r.json()
    assert body["data"]["tokenType"] == "Bearer"
    tokens["alice"] = body["data"]["accessToken"]


# ── 3. Customer profile ─────────────────────────────────────

@test("GET /me - returns current customer")
def test_get_me():
    r = api("GET", "/me", token=tokens["alice"], expected_status=200)
    body = r.json()
    data = body["data"]
    assert data["email"] == ALICE_EMAIL
    name = data.get("fullName") or data.get("full_name")
    assert name == "Alice Tester", f"Name: {name}"
    assert Decimal(data["balance"]) == Decimal("2500.00")
    assert data["currency"] == "USD"
    customer_ids["alice"] = data["id"]


@test("GET /me - no token returns 401")
def test_get_me_no_token():
    r = api("GET", "/me")
    assert r.status_code == 401


@test("GET /me - Bob's profile")
def test_get_me_bob():
    r = api("GET", "/me", token=tokens["bob"], expected_status=200)
    customer_ids["bob"] = r.json()["data"]["id"]


# ── 4. Recipients ────────────────────────────────────────────

@test("GET /customers/:id/recipients - Alice sees Bob as recipient")
def test_list_recipients():
    cid = customer_ids["alice"]
    r = api("GET", f"/customers/{cid}/recipients", token=tokens["alice"], expected_status=200)
    body = r.json()
    names = [rec.get("fullName") or rec.get("full_name") for rec in body["data"]]
    assert "Bob Tester" in names, f"Bob not in recipients: {names}"


# ── 5. Wallet ────────────────────────────────────────────────

@test("GET /customers/:id/wallet - shows welcome credit balance")
def test_get_wallet():
    cid = customer_ids["alice"]
    r = api("GET", f"/customers/{cid}/wallet", token=tokens["alice"], expected_status=200)
    data = r.json()["data"]
    assert Decimal(data["balance"]) == Decimal("2500.00")


@test("GET /customers/:id/wallet/entries - has WELCOME_CREDIT entry")
def test_wallet_entries():
    cid = customer_ids["alice"]
    r = api("GET", f"/customers/{cid}/wallet/entries", token=tokens["alice"], expected_status=200)
    body = r.json()
    types = [e.get("entryType") or e.get("entry_type") for e in body["data"]]
    assert "WELCOME_CREDIT" in types, f"No WELCOME_CREDIT in {types}"


# ── 6. Fee quote (domain rules) ─────────────────────────────

@test("GET /fees/quote?amount=100 - fee is 3% = $3.00")
def test_fee_quote_3pct():
    r = api("GET", "/fees/quote?amount=100.00", token=tokens["alice"],
            expected_status=200)
    data = r.json()["data"]
    assert Decimal(data["fee"]) == Decimal("3.00"), f"Fee {data['fee']} != 3.00"
    assert Decimal(data["total"]) == Decimal("103.00")


@test("GET /fees/quote?amount=10 - minimum fee $2.00 kicks in")
def test_fee_quote_minimum():
    r = api("GET", "/fees/quote?amount=10.00", token=tokens["alice"],
            expected_status=200)
    data = r.json()["data"]
    assert Decimal(data["fee"]) == Decimal("2.00"), f"Fee {data['fee']} != 2.00 (min)"
    assert Decimal(data["total"]) == Decimal("12.00")


@test("GET /fees/quote?amount=1000 - fee is $30.00")
def test_fee_quote_max_amount():
    r = api("GET", "/fees/quote?amount=1000.00", token=tokens["alice"],
            expected_status=200)
    data = r.json()["data"]
    assert Decimal(data["fee"]) == Decimal("30.00")


@test("GET /fees/quote?amount=5 - below minimum amount")
def test_fee_quote_too_low():
    r = api("GET", "/fees/quote?amount=5.00", token=tokens["alice"])
    assert r.status_code == 400 or r.status_code == 422


@test("GET /fees/quote?amount=1001 - above maximum amount")
def test_fee_quote_too_high():
    r = api("GET", "/fees/quote?amount=1001.00", token=tokens["alice"])
    assert r.status_code == 400 or r.status_code == 422


# ── 7. Transfers ─────────────────────────────────────────────

transfer_ids: dict[str, str] = {}
idempotency_keys: dict[str, str] = {}


def find_recipient_id(token: str, customer_id: str, target_name: str) -> str:
    r = api("GET", f"/customers/{customer_id}/recipients", token=token, expected_status=200)
    for rec in r.json()["data"]:
        name = rec.get("fullName") or rec.get("full_name")
        if name == target_name:
            return rec["id"]
    raise ValueError(f"Recipient {target_name} not found")


@test("POST /transfers - create transfer Alice->Bob $100")
def test_create_transfer():
    recipient_id = find_recipient_id(tokens["alice"], customer_ids["alice"], "Bob Tester")
    idem_key = str(uuid.uuid4())
    idempotency_keys["t1"] = idem_key
    r = api("POST", "/transfers", token=tokens["alice"], json={
        "customerId": customer_ids["alice"],
        "recipientId": recipient_id,
        "amount": "100.00",
    }, headers={"Idempotency-Key": idem_key}, expected_status=201)
    body = r.json()
    data = body["data"]
    transfer_ids["t1"] = data["id"]
    assert data["status"] == "PENDING"
    assert Decimal(data["amount"]) == Decimal("100.00")
    assert Decimal(data["fee"]) == Decimal("3.00")
    assert Decimal(data["total"]) == Decimal("103.00")


@test("POST /transfers - idempotent replay (same key) returns REPLAYED")
def test_idempotent_replay():
    recipient_id = find_recipient_id(tokens["alice"], customer_ids["alice"], "Bob Tester")
    r = api("POST", "/transfers", token=tokens["alice"], json={
        "customerId": customer_ids["alice"],
        "recipientId": recipient_id,
        "amount": "100.00",
    }, headers={"Idempotency-Key": idempotency_keys["t1"]}, expected_status=200)
    body = r.json()
    assert body["code"] == "REPLAYED"
    assert body["data"]["id"] == transfer_ids["t1"]


@test("POST /transfers - same key, different body returns 409")
def test_idempotent_different_body():
    recipient_id = find_recipient_id(tokens["alice"], customer_ids["alice"], "Bob Tester")
    r = api("POST", "/transfers", token=tokens["alice"], json={
        "customerId": customer_ids["alice"],
        "recipientId": recipient_id,
        "amount": "200.00",
    }, headers={"Idempotency-Key": idempotency_keys["t1"]})
    assert r.status_code == 409, f"Expected 409, got {r.status_code}"
    assert r.json()["code"] == "IDEMPOTENCY_KEY_REUSED"


@test("POST /transfers - missing Idempotency-Key")
def test_transfer_no_idem_key():
    recipient_id = find_recipient_id(tokens["alice"], customer_ids["alice"], "Bob Tester")
    r = api("POST", "/transfers", token=tokens["alice"], json={
        "customerId": customer_ids["alice"],
        "recipientId": recipient_id,
        "amount": "50.00",
    })
    assert r.status_code == 400 or r.status_code == 422


@test("POST /transfers - amount below $10 is rejected")
def test_transfer_amount_too_low():
    recipient_id = find_recipient_id(tokens["alice"], customer_ids["alice"], "Bob Tester")
    r = api("POST", "/transfers", token=tokens["alice"], json={
        "customerId": customer_ids["alice"],
        "recipientId": recipient_id,
        "amount": "5.00",
    }, headers={"Idempotency-Key": str(uuid.uuid4())})
    assert r.status_code == 400


@test("POST /transfers - amount above $1000 is rejected")
def test_transfer_amount_too_high():
    recipient_id = find_recipient_id(tokens["alice"], customer_ids["alice"], "Bob Tester")
    r = api("POST", "/transfers", token=tokens["alice"], json={
        "customerId": customer_ids["alice"],
        "recipientId": recipient_id,
        "amount": "1001.00",
    }, headers={"Idempotency-Key": str(uuid.uuid4())})
    assert r.status_code == 400


@test("GET /customers/:id/wallet - balance reduced by total (amount+fee hold)")
def test_wallet_after_transfer():
    cid = customer_ids["alice"]
    r = api("GET", f"/customers/{cid}/wallet", token=tokens["alice"], expected_status=200)
    balance = Decimal(r.json()["data"]["balance"])
    expected = Decimal("2500.00") - Decimal("103.00")
    assert balance == expected, f"Balance {balance} != {expected}"


@test("GET /transfers/:id - get transfer details")
def test_get_transfer():
    r = api("GET", f"/transfers/{transfer_ids['t1']}", token=tokens["alice"],
            expected_status=200)
    data = r.json()["data"]
    assert data["status"] == "PENDING"
    assert data["id"] == transfer_ids["t1"]


@test("GET /transfers/:id/events - has creation event (toStatus=PENDING)")
def test_get_transfer_events():
    r = api("GET", f"/transfers/{transfer_ids['t1']}/events", token=tokens["alice"],
            expected_status=200)
    events = r.json()["data"]
    assert len(events) >= 1, f"No events found"
    to_statuses = [e.get("toStatus") or e.get("to_status") for e in events]
    assert "PENDING" in to_statuses, f"No PENDING event: {to_statuses}"


@test("GET /customers/:id/transfers - lists Alice's transfers")
def test_list_transfers():
    cid = customer_ids["alice"]
    r = api("GET", f"/customers/{cid}/transfers", token=tokens["alice"], expected_status=200)
    body = r.json()
    assert len(body["data"]) >= 1
    ids = [t["id"] for t in body["data"]]
    assert transfer_ids["t1"] in ids


# ── 8. Cancel transfer ──────────────────────────────────────

@test("POST /transfers - create a second transfer to cancel")
def test_create_transfer_to_cancel():
    recipient_id = find_recipient_id(tokens["alice"], customer_ids["alice"], "Bob Tester")
    idem_key = str(uuid.uuid4())
    r = api("POST", "/transfers", token=tokens["alice"], json={
        "customerId": customer_ids["alice"],
        "recipientId": recipient_id,
        "amount": "50.00",
    }, headers={"Idempotency-Key": idem_key}, expected_status=201)
    transfer_ids["cancel_me"] = r.json()["data"]["id"]


@test("PATCH /transfers/:id/cancel - cancel succeeds")
def test_cancel_transfer():
    r = api("PATCH", f"/transfers/{transfer_ids['cancel_me']}/cancel",
            token=tokens["alice"], expected_status=200)
    data = r.json()["data"]
    assert data["status"] == "CANCELLED"


@test("PATCH /transfers/:id/cancel - second cancel returns 409")
def test_cancel_already_cancelled():
    r = api("PATCH", f"/transfers/{transfer_ids['cancel_me']}/cancel",
            token=tokens["alice"])
    assert r.status_code == 409, f"Expected 409, got {r.status_code}"
    assert r.json()["code"] == "TRANSFER_NOT_CANCELLABLE"


@test("GET /customers/:id/wallet - balance refunded after cancel")
def test_wallet_after_cancel():
    cid = customer_ids["alice"]
    r = api("GET", f"/customers/{cid}/wallet", token=tokens["alice"], expected_status=200)
    balance = Decimal(r.json()["data"]["balance"])
    expected = Decimal("2500.00") - Decimal("103.00")
    assert balance == expected, f"Balance {balance} != {expected}"


# ── 9. Wallet entries after transfer and cancel ──────────────

@test("GET /customers/:id/wallet/entries - has HOLD and REFUND entries")
def test_wallet_entries_after_ops():
    cid = customer_ids["alice"]
    r = api("GET", f"/customers/{cid}/wallet/entries", token=tokens["alice"], expected_status=200)
    types = [e.get("entryType") or e.get("entry_type") for e in r.json()["data"]]
    assert "TRANSFER_HOLD" in types, f"No TRANSFER_HOLD entry in {types}"
    assert "TRANSFER_REFUND" in types, f"No TRANSFER_REFUND entry in {types}"


# ── 10. Reporting (monthly summary) ─────────────────────────

@test("GET /customers/:id/summary - returns summary (may be empty for fresh user)")
def test_monthly_summary():
    cid = customer_ids["alice"]
    r = api("GET", f"/customers/{cid}/summary", token=tokens["alice"])
    assert r.status_code == 200 or r.status_code == 404


# ── 11. Cross-customer isolation ─────────────────────────────

@test("GET /transfers/:id - Bob can see transfer he is recipient of (200) or is blocked (403/404)")
def test_cross_customer_isolation():
    r = api("GET", f"/transfers/{transfer_ids['t1']}", token=tokens["bob"])
    assert r.status_code in (200, 403, 404), f"Expected 200/403/404, got {r.status_code}"


# ── 12. Auth: logout and token revocation ────────────────────

@test("POST /auth/logout - revokes token")
def test_logout():
    r = api("POST", "/auth/logout", token=tokens["alice"], expected_status=204)


@test("GET /me - revoked token returns 401")
def test_revoked_token():
    r = api("GET", "/me", token=tokens["alice"])
    assert r.status_code == 401, f"Expected 401, got {r.status_code}"


# ── 13. Seeded demo users ───────────────────────────────────

@test("POST /auth/login - seeded user Chipo can log in")
def test_login_seeded_chipo():
    r = api("POST", "/auth/login", json={
        "email": "chipo@demo.wiremit.test",
        "password": "Demo-Pass-2026!",
    }, expected_status=200)
    data = r.json()["data"]
    tokens["chipo"] = data.get("accessToken") or data.get("access_token")


@test("GET /me - Chipo has $2500 balance")
def test_chipo_balance():
    r = api("GET", "/me", token=tokens["chipo"], expected_status=200)
    data = r.json()["data"]
    name = data.get("fullName") or data.get("full_name")
    assert name == "Chipo Moyo", f"Name: {name}"
    assert Decimal(data["balance"]) == Decimal("2500.00")


# ── 14. Error response structure ─────────────────────────────

@test("Error response has correct envelope shape")
def test_error_envelope():
    r = api("GET", "/nonexistent-route")
    assert r.status_code == 404
    body = r.json()
    assert body["error"] is True
    assert "status" in body
    assert "code" in body
    assert "message" in body
    assert "data" in body and body["data"] is None
    assert "errors" in body
    assert "meta" in body
    assert "requestId" in body["meta"]
    assert "docsUrl" in body["meta"]


@test("Success response has correct envelope shape")
def test_success_envelope():
    r = api("GET", "/health", expected_status=200)
    # Health is NOT enveloped, so test with /me
    r2 = api("POST", "/auth/login", json={
        "email": BOB_EMAIL,
        "password": BOB_PASSWORD,
    }, expected_status=200)
    body = r2.json()
    assert body["error"] is False
    assert "status" in body
    assert "code" in body
    assert "message" in body
    assert "data" in body
    assert "errors" in body
    assert "meta" in body
    assert "requestId" in body["meta"]


# ── Run ──────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args()
    global BASE_URL
    BASE_URL = args.base_url

    print(f"Running E2E tests against {BASE_URL}\n")

    # Run all tests in order
    test_health()

    # Auth
    test_register_alice()
    test_register_bob()
    test_register_duplicate()
    test_login_wrong_password()
    test_login_nonexistent()
    test_login_alice()

    # Customer
    test_get_me()
    test_get_me_no_token()
    test_get_me_bob()

    # Recipients
    test_list_recipients()

    # Wallet
    test_get_wallet()
    test_wallet_entries()

    # Fee quote (domain rules)
    test_fee_quote_3pct()
    test_fee_quote_minimum()
    test_fee_quote_max_amount()
    test_fee_quote_too_low()
    test_fee_quote_too_high()

    # Transfers
    test_create_transfer()
    test_idempotent_replay()
    test_idempotent_different_body()
    test_transfer_no_idem_key()
    test_transfer_amount_too_low()
    test_transfer_amount_too_high()
    test_wallet_after_transfer()
    test_get_transfer()
    test_get_transfer_events()
    test_list_transfers()

    # Cancel
    test_create_transfer_to_cancel()
    test_cancel_transfer()
    test_cancel_already_cancelled()
    test_wallet_after_cancel()
    test_wallet_entries_after_ops()

    # Reporting
    test_monthly_summary()

    # Cross-customer isolation
    test_cross_customer_isolation()

    # Logout and revocation
    test_logout()
    test_revoked_token()

    # Seeded demo users
    test_login_seeded_chipo()
    test_chipo_balance()

    # Envelope structure
    test_error_envelope()
    test_success_envelope()

    return report.summary()


if __name__ == "__main__":
    sys.exit(main())
