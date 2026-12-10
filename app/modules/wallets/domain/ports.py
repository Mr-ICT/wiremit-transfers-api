from decimal import Decimal
from typing import Protocol
from uuid import UUID

from .entities import EntryType, Wallet, WalletEntry


class WalletRepository(Protocol):
    async def create_customer_wallet(
        self, customer_id: UUID, starting_balance: Decimal
    ) -> Wallet: ...

    async def find_by_customer(self, customer_id: UUID) -> Wallet | None: ...

    async def hold(self, customer_id: UUID, total: Decimal) -> Decimal:
        """Debit total from the customer's wallet. Returns new balance.
        Raises InsufficientFunds if balance < total."""
        ...

    async def credit(self, customer_id: UUID, amount: Decimal) -> Decimal:
        """Credit amount to the customer's wallet. Returns new balance."""
        ...

    async def credit_fees(self, amount: Decimal) -> Decimal:
        """Credit amount to the fees wallet. Returns new balance."""
        ...

    async def find_fees_wallet(self) -> Wallet | None: ...

    async def ensure_fees_wallet(self) -> Wallet: ...


class WalletEntryRepository(Protocol):
    async def add(
        self,
        wallet_id: UUID,
        transfer_id: UUID | None,
        entry_type: EntryType,
        amount: Decimal,
        balance_after: Decimal,
    ) -> WalletEntry: ...

    async def list_for_wallet(
        self, wallet_id: UUID, *, limit: int = 20, after_id: int | None = None
    ) -> list[WalletEntry]: ...
