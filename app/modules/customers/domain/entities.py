from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Customer:
    id: UUID
    full_name: str
    email: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Recipient:
    id: UUID
    customer_id: UUID
    recipient_customer_id: UUID
    full_name: str
    created_at: datetime
