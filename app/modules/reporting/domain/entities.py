from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class MonthlySummary:
    customer_id: UUID
    month: date
    transfer_count: int
    total_amount: Decimal
    total_fees: Decimal
    updated_at: datetime
