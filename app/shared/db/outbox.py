"""Outbox: append-only event log for async processing by the worker."""

from uuid import UUID

from sqlalchemy import text

from app.shared.db.transaction import current_session


async def write_outbox(
    event_type: str,
    transfer_id: UUID,
    payload: dict,
    request_id: str | None = None,
) -> int:
    session = current_session()
    result = await session.execute(
        text("""
            INSERT INTO outbox (event_type, transfer_id, payload, request_id, created_at)
            VALUES (:event_type, :transfer_id, CAST(:payload AS jsonb), :request_id, now())
            RETURNING id
        """),
        {
            "event_type": event_type,
            "transfer_id": transfer_id,
            "payload": __import__("json").dumps(payload),
            "request_id": request_id,
        },
    )
    return result.scalar_one()


async def mark_processed(consumer: str, event_id: int) -> bool:
    session = current_session()
    result = await session.execute(
        text("""
            INSERT INTO processed_events (consumer, event_id, processed_at)
            VALUES (:consumer, :event_id, now())
            ON CONFLICT (consumer, event_id) DO NOTHING
            RETURNING event_id
        """),
        {"consumer": consumer, "event_id": event_id},
    )
    return result.first() is not None
