from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class WalletKind(StrEnum):
    CUSTOMER = "CUSTOMER"
    FEES = "FEES"


class EntryType(StrEnum):
    WELCOME_CREDIT = "WELCOME_CREDIT"
    TRANSFER_HOLD = "TRANSFER_HOLD"
    TRANSFER_REFUND = "TRANSFER_REFUND"
    TRANSFER_CREDIT = "TRANSFER_CREDIT"
    FEE_INCOME = "FEE_INCOME"


@dataclass(frozen=True, slots=True)
class Wallet:
    id: UUID
    customer_id: UUID | None
    kind: WalletKind
    balance: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class WalletEntry:
    id: int
    wallet_id: UUID
    transfer_id: UUID | None
    entry_type: EntryType
    amount: Decimal
    balance_after: Decimal
    created_at: datetime
