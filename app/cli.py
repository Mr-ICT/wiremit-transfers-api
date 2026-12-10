"""CLI entry point: seed-ledger, rebuild-summaries, demo commands.

Usage:
    python -m app.cli seed-ledger
    python -m app.cli rebuild-summaries
    python -m app.cli demo idempotency
    python -m app.cli demo race
"""

import asyncio
import json
import os
import sys
import uuid

from app.shared.config import get_settings
from app.shared.db.engine import dispose_engine, init_engine


async def seed_ledger() -> None:
    """Rebuild wallet entries from transfer and wallet history.

    Ensures the fees wallet exists, then checks conservation invariant (d).
    """
    from sqlalchemy import text
    from app.shared.db.engine import get_session_factory

    factory = get_session_factory()
    async with factory() as session, session.begin():
        # Ensure fees wallet exists
        await session.execute(
            text("""
                INSERT INTO wallets (customer_id, kind, balance, currency, created_at, updated_at)
                VALUES (NULL, 'FEES', 0.00, 'USD', now(), now())
                ON CONFLICT (kind) WHERE kind = 'FEES' DO NOTHING
            """)
        )

        # Conservation check
        result = await session.execute(
            text("""
                SELECT
                    (SELECT coalesce(sum(balance), 0) FROM wallets) AS total_balances,
                    (SELECT coalesce(sum(amount), 0) FROM wallet_entries WHERE entry_type = 'WELCOME_CREDIT') AS total_credits,
                    (SELECT coalesce(sum(balance), 0) FROM wallets)
                        = (SELECT coalesce(sum(amount), 0) FROM wallet_entries WHERE entry_type = 'WELCOME_CREDIT') AS totals_match,
                    NOT EXISTS (
                        SELECT 1 FROM wallets w
                        WHERE w.balance <> (SELECT coalesce(sum(e.amount), 0) FROM wallet_entries e WHERE e.wallet_id = w.id)
                    ) AS every_wallet_matches_its_ledger
            """)
        )
        row = result.one()
        print(f"Total balances:     {row.total_balances}")
        print(f"Total credits:      {row.total_credits}")
        print(f"Totals match:       {row.totals_match}")
        print(f"Every wallet OK:    {row.every_wallet_matches_its_ledger}")
        if not row.totals_match or not row.every_wallet_matches_its_ledger:
            print("CONSERVATION CHECK FAILED", file=sys.stderr)
            sys.exit(1)
        print("Conservation check passed.")


async def rebuild_summaries() -> None:
    """Truncate customer_monthly_summaries and replay from transfers."""
    from decimal import Decimal
    from sqlalchemy import text
    from app.shared.db.engine import get_session_factory

    factory = get_session_factory()
    async with factory() as session, session.begin():
        await session.execute(text("DELETE FROM customer_monthly_summaries"))

        result = await session.execute(
            text("""
                SELECT
                    t.customer_id,
                    date_trunc('month', t.created_at)::date AS month,
                    count(*) AS transfer_count,
                    sum(t.amount) AS total_amount,
                    sum(t.fee) AS total_fees
                FROM transfers t
                WHERE t.status IN ('PENDING', 'PAID')
                GROUP BY t.customer_id, date_trunc('month', t.created_at)::date
            """)
        )
        rows = result.all()
        for row in rows:
            await session.execute(
                text("""
                    INSERT INTO customer_monthly_summaries
                        (customer_id, month, transfer_count, total_amount, total_fees, updated_at)
                    VALUES (:cid, :month, :cnt, :amt, :fees, now())
                """),
                {
                    "cid": row.customer_id,
                    "month": row.month,
                    "cnt": row.transfer_count,
                    "amt": row.total_amount,
                    "fees": row.total_fees,
                },
            )
        print(f"Rebuilt summaries for {len(rows)} customer-months.")


BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")


def _post(path: str, body: dict | None = None, *, token: str | None = None, headers: dict | None = None) -> dict:
    import urllib.request
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if headers:
        h.update(headers)
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def _get(path: str, *, token: str | None = None) -> dict:
    import urllib.request
    h = {}
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{BASE_URL}{path}", headers=h, method="GET")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def _login(email: str, password: str = "Demo-Pass-2026!") -> str:
    resp = _post("/auth/login", {"email": email, "password": password})
    return resp["data"]["accessToken"]


def demo_idempotency() -> None:
    """Send the same transfer twice with one Idempotency-Key."""
    print("=== Demo: Idempotency ===\n")

    token = _login("chipo@demo.wiremit.test")
    print("Logged in as Chipo.\n")

    me = _get("/me", token=token)
    customer_id = me["data"]["id"]

    recipients = _get(f"/customers/{customer_id}/recipients", token=token)
    recipient_id = recipients["data"][0]["id"]
    recipient_name = recipients["data"][0]["fullName"]
    print(f"Recipient: {recipient_name} ({recipient_id})\n")

    idem_key = str(uuid.uuid4())
    body = {
        "customerId": customer_id,
        "recipientId": recipient_id,
        "amount": "25.00",
    }

    print(f"Idempotency-Key: {idem_key}\n")

    print("--- Request 1 ---")
    r1 = _post("/transfers", body, token=token, headers={"Idempotency-Key": idem_key})
    print(f"Status: {r1.get('status')}  Code: {r1.get('code')}")
    print(f"Message: {r1.get('message')}\n")

    print("--- Request 2 (same key) ---")
    r2 = _post("/transfers", body, token=token, headers={"Idempotency-Key": idem_key})
    print(f"Status: {r2.get('status')}  Code: {r2.get('code')}")
    print(f"Message: {r2.get('message')}\n")

    if r2.get("code") == "REPLAYED":
        print("Second request correctly returned REPLAYED.")
    else:
        print("UNEXPECTED: second request did not return REPLAYED.", file=sys.stderr)
        sys.exit(1)


def demo_race() -> None:
    """Two parallel 1000.00 transfers from a wallet with only enough for one."""
    import concurrent.futures

    print("=== Demo: Race condition ===\n")

    email = f"racer-{uuid.uuid4().hex[:8]}@demo.wiremit.test"
    name = "Race Tester"
    password = "Demo-Pass-2026!"

    print(f"Registering {email}...")
    r = _post("/auth/register", {"fullName": name, "email": email, "password": password})
    if r.get("code") != "CREATED":
        print(f"Register failed: {r}", file=sys.stderr)
        sys.exit(1)

    token = _login(email, password)
    me = _get("/me", token=token)
    customer_id = me["data"]["id"]
    balance = me["data"]["balance"]
    print(f"Balance: {balance}\n")

    recipients = _get(f"/customers/{customer_id}/recipients", token=token)
    if not recipients["data"]:
        print("No recipients available. Need at least one other customer.", file=sys.stderr)
        sys.exit(1)
    recipient_id = recipients["data"][0]["id"]

    print("Sending 1000.00 to bring balance down to ~1470.00...")
    r = _post("/transfers", {
        "customerId": customer_id,
        "recipientId": recipient_id,
        "amount": "1000.00",
    }, token=token, headers={"Idempotency-Key": str(uuid.uuid4())})
    if r.get("code") not in ("CREATED", "OK"):
        print(f"First transfer failed: {r}", file=sys.stderr)
        sys.exit(1)

    me = _get("/me", token=token)
    balance = me["data"]["balance"]
    print(f"Balance after first send: {balance}\n")

    print("Firing two 1000.00 transfers in parallel...")

    def send_transfer(key: str) -> dict:
        return _post("/transfers", {
            "customerId": customer_id,
            "recipientId": recipient_id,
            "amount": "1000.00",
        }, token=token, headers={"Idempotency-Key": key})

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(send_transfer, str(uuid.uuid4()))
        f2 = pool.submit(send_transfer, str(uuid.uuid4()))
        r1, r2 = f1.result(), f2.result()

    print(f"  Transfer A: {r1.get('status')} {r1.get('code')} — {r1.get('message')}")
    print(f"  Transfer B: {r2.get('status')} {r2.get('code')} — {r2.get('message')}\n")

    codes = {r1.get("code"), r2.get("code")}
    if "CREATED" in codes and "INSUFFICIENT_FUNDS" in codes:
        print("One succeeded, one was rejected. Race condition handled correctly.")
    elif codes == {"CREATED"}:
        print("WARNING: both succeeded — the hold might not be safe!", file=sys.stderr)
    else:
        print(f"Results: {codes}")

    me = _get("/me", token=token)
    print(f"Final balance: {me['data']['balance']}")


async def main() -> None:
    args = sys.argv[1:]
    if not args:
        print("Usage: python -m app.cli <command>")
        print("Commands: seed-ledger, rebuild-summaries, export-openapi, demo idempotency, demo race")
        sys.exit(1)

    cmd = args[0]

    if cmd == "export-openapi":
        from pathlib import Path
        from app.main import create_app
        app = create_app()
        schema = json.dumps(app.openapi(), indent=2, ensure_ascii=False)
        out = Path(args[1]) if len(args) > 1 else Path("docs/openapi.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(schema + "\n", encoding="utf-8")
        print(f"Wrote {out}")
        return

    if cmd == "demo":
        if len(args) < 2:
            print("Usage: python -m app.cli demo <idempotency|race>", file=sys.stderr)
            sys.exit(1)
        sub = args[1]
        if sub == "idempotency":
            demo_idempotency()
        elif sub == "race":
            demo_race()
        else:
            print(f"Unknown demo: {sub}", file=sys.stderr)
            sys.exit(1)
        return

    settings = get_settings()
    url = settings.database_url_unpooled.get_secret_value() if settings.database_url_unpooled else settings.database_url.get_secret_value()
    init_engine(url, pooler=False)
    try:
        if cmd == "seed-ledger":
            await seed_ledger()
        elif cmd == "rebuild-summaries":
            await rebuild_summaries()
        else:
            print(f"Unknown command: {cmd}", file=sys.stderr)
            sys.exit(1)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
