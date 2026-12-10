"""CLI entry point: seed-ledger, rebuild-summaries, demo commands.

Usage:
    python -m app.cli seed-ledger
    python -m app.cli demo idempotency
    python -m app.cli demo race
"""

import asyncio
import sys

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


async def main() -> None:
    settings = get_settings()
    url = settings.database_url_unpooled.get_secret_value() if settings.database_url_unpooled else settings.database_url.get_secret_value()
    init_engine(url, pooler=False)
    try:
        args = sys.argv[1:]
        if not args:
            print("Usage: python -m app.cli <command>")
            print("Commands: seed-ledger")
            sys.exit(1)

        cmd = args[0]
        if cmd == "seed-ledger":
            await seed_ledger()
        else:
            print(f"Unknown command: {cmd}", file=sys.stderr)
            sys.exit(1)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
