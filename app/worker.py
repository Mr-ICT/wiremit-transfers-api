"""Settlement worker: polls the outbox, settles PENDING transfers.

Run with: python -m app.worker
Or via docker compose (the worker service).

The worker picks unprocessed transfer.created events older than SETTLEMENT_DELAY_SECONDS,
simulates the payment provider (amounts ending in .13 fail, all others are PAID), and posts
wallet entries accordingly.
"""

import asyncio
import logging
import os
import sys
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.shared.config import get_settings
from app.shared.db.engine import dispose_engine, get_session_factory, init_engine
from app.shared.db.outbox import mark_processed
from app.shared.logging import configure_logging

logger = logging.getLogger(__name__)

POLL_INTERVAL = 2


def _simulated_provider_result(amount: Decimal) -> str:
    if str(amount).endswith(".13"):
        return "FAILED"
    return "PAID"


async def _settle_one(event_id: int, transfer_id: UUID, payload: dict) -> None:
    """Process one transfer.created event: settle the transfer to PAID or FAILED."""
    factory = get_session_factory()

    async with factory() as session, session.begin():
        from app.shared.db.transaction import _session as session_var
        token = session_var.set(session)
        try:
            already = await session.execute(
                text("SELECT 1 FROM processed_events WHERE consumer = 'settlement' AND event_id = :eid"),
                {"eid": event_id},
            )
            if already.first() is not None:
                return

            amount = Decimal(payload["amount"])
            fee = Decimal(payload["fee"])
            total = Decimal(payload["total"])
            customer_id = UUID(payload["customerId"])
            new_status = _simulated_provider_result(amount)

            result = await session.execute(
                text("""
                    UPDATE transfers SET status = :new_status, updated_at = now()
                    WHERE id = :tid AND status = 'PENDING'
                    RETURNING id
                """),
                {"tid": transfer_id, "new_status": new_status},
            )
            if result.first() is None:
                await mark_processed("settlement", event_id)
                return

            await session.execute(
                text("""
                    INSERT INTO transfer_events (transfer_id, from_status, to_status, reason, created_at)
                    VALUES (:tid, 'PENDING', :to_status, :reason, now())
                """),
                {
                    "tid": transfer_id,
                    "to_status": new_status,
                    "reason": "Settled by provider." if new_status == "PAID" else "Provider declined.",
                },
            )

            if new_status == "PAID":
                recipient_row = await session.execute(
                    text("""
                        SELECT r.recipient_customer_id
                        FROM transfers t JOIN recipients r ON r.id = t.recipient_id
                        WHERE t.id = :tid
                    """),
                    {"tid": transfer_id},
                )
                recipient_customer_id = recipient_row.scalar_one()

                # Credit recipient
                r_balance = await session.execute(
                    text("UPDATE wallets SET balance = balance + :amount, updated_at = now() WHERE customer_id = :cid RETURNING id, balance"),
                    {"cid": recipient_customer_id, "amount": amount},
                )
                r_row = r_balance.one()
                await session.execute(
                    text("""
                        INSERT INTO wallet_entries (wallet_id, transfer_id, entry_type, amount, balance_after, created_at)
                        VALUES (:wid, :tid, 'TRANSFER_CREDIT', :amount, :balance, now())
                    """),
                    {"wid": r_row.id, "tid": transfer_id, "amount": amount, "balance": r_row.balance},
                )

                # Credit fees wallet
                f_balance = await session.execute(
                    text("UPDATE wallets SET balance = balance + :fee, updated_at = now() WHERE kind = 'FEES' RETURNING id, balance"),
                    {"fee": fee},
                )
                f_row = f_balance.one()
                await session.execute(
                    text("""
                        INSERT INTO wallet_entries (wallet_id, transfer_id, entry_type, amount, balance_after, created_at)
                        VALUES (:wid, :tid, 'FEE_INCOME', :fee, :balance, now())
                    """),
                    {"wid": f_row.id, "tid": transfer_id, "fee": fee, "balance": f_row.balance},
                )

                await write_outbox_raw(session, "transfer.paid", transfer_id, payload)

            else:
                # FAILED: refund total to sender
                s_balance = await session.execute(
                    text("UPDATE wallets SET balance = balance + :total, updated_at = now() WHERE customer_id = :cid RETURNING id, balance"),
                    {"cid": customer_id, "total": total},
                )
                s_row = s_balance.one()
                await session.execute(
                    text("""
                        INSERT INTO wallet_entries (wallet_id, transfer_id, entry_type, amount, balance_after, created_at)
                        VALUES (:wid, :tid, 'TRANSFER_REFUND', :total, :balance, now())
                    """),
                    {"wid": s_row.id, "tid": transfer_id, "total": total, "balance": s_row.balance},
                )

                await write_outbox_raw(session, "transfer.failed", transfer_id, payload)

            await mark_processed("settlement", event_id)
            logger.info("settled transfer %s → %s", transfer_id, new_status)
        finally:
            session_var.reset(token)


async def write_outbox_raw(session, event_type: str, transfer_id: UUID, payload: dict) -> None:
    import json as _json
    await session.execute(
        text("""
            INSERT INTO outbox (event_type, transfer_id, payload, created_at)
            VALUES (:event_type, :transfer_id, :payload::jsonb, now())
        """),
        {
            "event_type": event_type,
            "transfer_id": transfer_id,
            "payload": _json.dumps(payload),
        },
    )


async def _project_summary(event_id: int, event_type: str, payload: dict) -> None:
    """Update monthly summary from an outbox event."""
    factory = get_session_factory()

    async with factory() as session, session.begin():
        from app.shared.db.transaction import _session as session_var
        token = session_var.set(session)
        try:
            already = await session.execute(
                text("SELECT 1 FROM processed_events WHERE consumer = 'reporting' AND event_id = :eid"),
                {"eid": event_id},
            )
            if already.first() is not None:
                return

            customer_id = UUID(payload["customerId"])
            amount = Decimal(payload["amount"])
            fee = Decimal(payload["fee"])

            # Get the transfer's created_at to determine which month
            t_result = await session.execute(
                text("SELECT created_at FROM transfers WHERE id = :tid"),
                {"tid": UUID(payload["transferId"])},
            )
            t_row = t_result.first()
            if t_row is None:
                await mark_processed("reporting", event_id)
                return

            month = t_row.created_at.replace(day=1, hour=0, minute=0, second=0, microsecond=0).date()

            if event_type == "transfer.created":
                delta_count, delta_amount, delta_fees = 1, amount, fee
            elif event_type in ("transfer.cancelled", "transfer.failed"):
                delta_count, delta_amount, delta_fees = -1, -amount, -fee
            else:
                # transfer.paid changes nothing
                await mark_processed("reporting", event_id)
                return

            await session.execute(
                text("""
                    INSERT INTO customer_monthly_summaries
                        (customer_id, month, transfer_count, total_amount, total_fees, updated_at)
                    VALUES (:cid, :month, :dc, :da, :df, now())
                    ON CONFLICT (customer_id, month) DO UPDATE SET
                        transfer_count = customer_monthly_summaries.transfer_count + :dc,
                        total_amount   = customer_monthly_summaries.total_amount + :da,
                        total_fees     = customer_monthly_summaries.total_fees + :df,
                        updated_at     = now()
                """),
                {
                    "cid": customer_id,
                    "month": month,
                    "dc": delta_count,
                    "da": delta_amount,
                    "df": delta_fees,
                },
            )
            await mark_processed("reporting", event_id)
            logger.info("projected summary for customer %s month %s (%s)", customer_id, month, event_type)
        finally:
            session_var.reset(token)


async def poll_reporting() -> int:
    """Pick and project unprocessed outbox events into summaries."""
    factory = get_session_factory()

    async with factory() as session:
        result = await session.execute(
            text("""
                SELECT o.id AS event_id, o.event_type, o.transfer_id, o.payload
                FROM outbox o
                WHERE o.event_type IN ('transfer.created', 'transfer.cancelled', 'transfer.failed')
                  AND NOT EXISTS (
                    SELECT 1 FROM processed_events pe
                    WHERE pe.consumer = 'reporting' AND pe.event_id = o.id
                  )
                ORDER BY o.id
                LIMIT 20
            """)
        )
        rows = result.all()

    count = 0
    for row in rows:
        import json as _json
        payload = row.payload if isinstance(row.payload, dict) else _json.loads(row.payload)
        await _project_summary(row.event_id, row.event_type, payload)
        count += 1
    return count


async def poll_once(settings) -> int:
    """Pick and settle unprocessed transfer.created events. Returns count processed."""
    factory = get_session_factory()
    delay = settings.settlement_delay_seconds

    async with factory() as session:
        result = await session.execute(
            text("""
                SELECT o.id AS event_id, o.transfer_id, o.payload
                FROM outbox o
                WHERE o.event_type = 'transfer.created'
                  AND o.created_at < now() - make_interval(secs => :delay)
                  AND NOT EXISTS (
                    SELECT 1 FROM processed_events pe
                    WHERE pe.consumer = 'settlement' AND pe.event_id = o.id
                  )
                ORDER BY o.id
                LIMIT 10
                FOR UPDATE OF o SKIP LOCKED
            """),
            {"delay": delay},
        )
        rows = result.all()

    count = 0
    for row in rows:
        import json as _json
        payload = row.payload if isinstance(row.payload, dict) else _json.loads(row.payload)
        await _settle_one(row.event_id, row.transfer_id, payload)
        count += 1
    return count


async def run_forever() -> None:
    configure_logging()
    settings = get_settings()
    init_engine(settings.database_url.get_secret_value(), pooler=settings.database_pooler)
    logger.info("worker started, polling every %ss, settlement delay %ss", POLL_INTERVAL, settings.settlement_delay_seconds)

    try:
        while True:
            try:
                count = await poll_once(settings)
                if count:
                    logger.info("settled %d events", count)
                r_count = await poll_reporting()
                if r_count:
                    logger.info("projected %d summary events", r_count)
            except Exception:
                logger.exception("poll error")
            await asyncio.sleep(POLL_INTERVAL)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(run_forever())
