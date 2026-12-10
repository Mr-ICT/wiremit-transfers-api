from decimal import Decimal
from uuid import UUID

from pydantic import Field

from app.shared.web.envelope import CamelModel, UtcDateTime


class CreateTransferRequest(CamelModel):
    customer_id: UUID
    recipient_id: UUID
    amount: Decimal = Field(ge=Decimal("10.00"), le=Decimal("1000.00"), decimal_places=2)


class TransferResponse(CamelModel):
    id: UUID
    customer_id: UUID
    recipient_id: UUID
    sender_name: str
    recipient_name: str
    direction: str
    amount: str
    fee: str
    total: str
    currency: str
    status: str
    created_at: UtcDateTime
    updated_at: UtcDateTime


class TransferEventResponse(CamelModel):
    id: int
    from_status: str | None
    to_status: str
    reason: str | None
    created_at: UtcDateTime
