from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class TransferStatus(StrEnum):
    PENDING = "PENDING"
    PAID = "PAID"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


FINAL_STATUSES = frozenset({TransferStatus.PAID, TransferStatus.FAILED, TransferStatus.CANCELLED})


@dataclass(frozen=True, slots=True)
class Transfer:
    id: UUID
    customer_id: UUID
    recipient_id: UUID
    amount: Decimal
    fee: Decimal
    total: Decimal
    currency: str
    status: TransferStatus
    idempotency_key: str
    request_hash: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class TransferEvent:
    id: int
    transfer_id: UUID
    from_status: TransferStatus | None
    to_status: TransferStatus
    reason: str | None
    created_at: datetime
