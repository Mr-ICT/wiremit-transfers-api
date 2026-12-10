from decimal import Decimal
from typing import Protocol
from uuid import UUID

from app.shared.web.pagination import Cursor, CursorPage

from .entities import Transfer, TransferEvent, TransferStatus


class TransferRepository(Protocol):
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
        """Insert a new transfer. Returns None if the idempotency key conflicts (DO NOTHING)."""
        ...

    async def find_by_id(self, transfer_id: UUID) -> Transfer | None: ...

    async def find_by_idempotency_key(
        self, customer_id: UUID, idempotency_key: str
    ) -> Transfer | None: ...

    async def cancel(self, transfer_id: UUID) -> Transfer | None:
        """Atomic PENDING → CANCELLED. Returns the updated transfer, or None if not PENDING."""
        ...

    async def list_for_customer(
        self,
        customer_id: UUID,
        *,
        direction: str = "sent",
        status: TransferStatus | None = None,
        limit: int,
        cursor: Cursor | None = None,
    ) -> CursorPage[Transfer]: ...


class TransferEventRepository(Protocol):
    async def add(
        self,
        transfer_id: UUID,
        from_status: TransferStatus | None,
        to_status: TransferStatus,
        reason: str | None = None,
    ) -> TransferEvent: ...

    async def list_for_transfer(self, transfer_id: UUID) -> list[TransferEvent]: ...
