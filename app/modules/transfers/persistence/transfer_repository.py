from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app.shared.db.transaction import current_session
from app.shared.web.pagination import Cursor, CursorPage, encode_cursor

from ..domain.entities import Transfer, TransferStatus
from .models import TransferModel


def _to_entity(row: TransferModel) -> Transfer:
    return Transfer(
        id=row.id,
        customer_id=row.customer_id,
        recipient_id=row.recipient_id,
        amount=row.amount,
        fee=row.fee,
        total=row.total,
        currency=row.currency,
        status=TransferStatus(row.status),
        idempotency_key=row.idempotency_key,
        request_hash=row.request_hash,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SqlTransferRepository:
    async def insert(
        self,
        customer_id: UUID,
        recipient_id: UUID,
        amount: Decimal,
        fee: Decimal,
        total: Decimal,
        idempotency_key: str,
        request_hash: str,
    ) -> Transfer | None:
        session = current_session()
        stmt = (
            insert(TransferModel)
            .values(
                customer_id=customer_id,
                recipient_id=recipient_id,
                amount=amount,
                fee=fee,
                total=total,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
            )
            .on_conflict_do_nothing(constraint="uq_transfers_customer_idempotency")
            .returning(TransferModel)
        )
        result = await session.execute(stmt)
        row = result.scalars().first()
        return _to_entity(row) if row else None

    async def find_by_id(self, transfer_id: UUID) -> Transfer | None:
        session = current_session()
        row = await session.get(TransferModel, transfer_id)
        return _to_entity(row) if row else None

    async def find_by_idempotency_key(
        self, customer_id: UUID, idempotency_key: str
    ) -> Transfer | None:
        session = current_session()
        result = await session.execute(
            text(
                "SELECT * FROM transfers "
                "WHERE customer_id = :cid AND idempotency_key = :key"
            ),
            {"cid": customer_id, "key": idempotency_key},
        )
        row = result.mappings().first()
        if row is None:
            return None
        return Transfer(
            id=row["id"],
            customer_id=row["customer_id"],
            recipient_id=row["recipient_id"],
            amount=row["amount"],
            fee=row["fee"],
            total=row["total"],
            currency=row["currency"],
            status=TransferStatus(row["status"]),
            idempotency_key=row["idempotency_key"],
            request_hash=row["request_hash"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def cancel(self, transfer_id: UUID) -> Transfer | None:
        session = current_session()
        result = await session.execute(
            text(
                "UPDATE transfers SET status = 'CANCELLED', updated_at = now() "
                "WHERE id = :id AND status = 'PENDING' "
                "RETURNING *"
            ),
            {"id": transfer_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        return Transfer(
            id=row["id"],
            customer_id=row["customer_id"],
            recipient_id=row["recipient_id"],
            amount=row["amount"],
            fee=row["fee"],
            total=row["total"],
            currency=row["currency"],
            status=TransferStatus(row["status"]),
            idempotency_key=row["idempotency_key"],
            request_hash=row["request_hash"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def list_for_customer(
        self,
        customer_id: UUID,
        *,
        direction: str = "sent",
        status: TransferStatus | None = None,
        limit: int,
        cursor: Cursor | None = None,
    ) -> CursorPage[Transfer]:
        session = current_session()
        params: dict = {"cid": customer_id, "lim": limit + 1}
        if direction == "received":
            where = [
                "recipient_id IN ("
                "SELECT id FROM recipients WHERE recipient_customer_id = :cid"
                ")"
            ]
        else:
            where = ["customer_id = :cid"]
        if status is not None:
            where.append("status = :status")
            params["status"] = status.value
        if cursor is not None:
            where.append("(created_at, id) < (:cursor_at, :cursor_id)")
            params["cursor_at"] = cursor.created_at
            params["cursor_id"] = cursor.id
        sql = (
            "SELECT * FROM transfers WHERE "
            + " AND ".join(where)
            + " ORDER BY created_at DESC, id DESC LIMIT :lim"
        )
        result = await session.execute(text(sql), params)
        rows = result.mappings().all()
        has_more = len(rows) > limit
        items = [
            Transfer(
                id=r["id"],
                customer_id=r["customer_id"],
                recipient_id=r["recipient_id"],
                amount=r["amount"],
                fee=r["fee"],
                total=r["total"],
                currency=r["currency"],
                status=TransferStatus(r["status"]),
                idempotency_key=r["idempotency_key"],
                request_hash=r["request_hash"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows[:limit]
        ]
        next_cursor = (
            encode_cursor(items[-1].created_at, items[-1].id) if has_more else None
        )
        return CursorPage(
            items=items, limit=limit, has_more=has_more, next_cursor=next_cursor
        )
