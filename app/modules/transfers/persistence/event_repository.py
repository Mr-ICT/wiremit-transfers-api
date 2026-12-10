from uuid import UUID

from sqlalchemy import text

from app.shared.db.transaction import current_session

from ..domain.entities import TransferEvent, TransferStatus
from .models import TransferEventModel


class SqlTransferEventRepository:
    async def add(
        self,
        transfer_id: UUID,
        from_status: TransferStatus | None,
        to_status: TransferStatus,
        reason: str | None = None,
    ) -> TransferEvent:
        session = current_session()
        result = await session.execute(
            text(
                "INSERT INTO transfer_events (transfer_id, from_status, to_status, reason) "
                "VALUES (:tid, :from_s, :to_s, :reason) "
                "RETURNING id, transfer_id, from_status, to_status, reason, created_at"
            ),
            {
                "tid": transfer_id,
                "from_s": from_status.value if from_status else None,
                "to_s": to_status.value,
                "reason": reason,
            },
        )
        row = result.mappings().one()
        return TransferEvent(
            id=row["id"],
            transfer_id=row["transfer_id"],
            from_status=TransferStatus(row["from_status"]) if row["from_status"] else None,
            to_status=TransferStatus(row["to_status"]),
            reason=row["reason"],
            created_at=row["created_at"],
        )

    async def list_for_transfer(self, transfer_id: UUID) -> list[TransferEvent]:
        session = current_session()
        result = await session.execute(
            text(
                "SELECT id, transfer_id, from_status, to_status, reason, created_at "
                "FROM transfer_events WHERE transfer_id = :tid ORDER BY id"
            ),
            {"tid": transfer_id},
        )
        return [
            TransferEvent(
                id=row["id"],
                transfer_id=row["transfer_id"],
                from_status=TransferStatus(row["from_status"]) if row["from_status"] else None,
                to_status=TransferStatus(row["to_status"]),
                reason=row["reason"],
                created_at=row["created_at"],
            )
            for row in result.mappings().all()
        ]
