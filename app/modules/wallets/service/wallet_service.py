from decimal import Decimal
from uuid import UUID

from app.modules.wallets.domain.entities import EntryType, Wallet, WalletEntry
from app.modules.wallets.domain.ports import WalletEntryRepository, WalletRepository
from app.shared.db.transaction import transactional


class WalletService:
    def __init__(
        self,
        wallets: WalletRepository,
        entries: WalletEntryRepository,
    ) -> None:
        self._wallets = wallets
        self._entries = entries

    @transactional
    async def create_wallet(
        self, customer_id: UUID, starting_balance: Decimal
    ) -> tuple[Wallet, WalletEntry]:
        wallet = await self._wallets.create_customer_wallet(customer_id, starting_balance)
        entry = await self._entries.add(
            wallet_id=wallet.id,
            transfer_id=None,
            entry_type=EntryType.WELCOME_CREDIT,
            amount=starting_balance,
            balance_after=starting_balance,
        )
        return wallet, entry

    @transactional
    async def hold(
        self, customer_id: UUID, transfer_id: UUID, total: Decimal
    ) -> WalletEntry:
        new_balance = await self._wallets.hold(customer_id, total)
        wallet = await self._wallets.find_by_customer(customer_id)
        assert wallet is not None
        return await self._entries.add(
            wallet_id=wallet.id,
            transfer_id=transfer_id,
            entry_type=EntryType.TRANSFER_HOLD,
            amount=-total,
            balance_after=new_balance,
        )

    @transactional
    async def refund(
        self, customer_id: UUID, transfer_id: UUID, total: Decimal
    ) -> WalletEntry:
        new_balance = await self._wallets.credit(customer_id, total)
        wallet = await self._wallets.find_by_customer(customer_id)
        assert wallet is not None
        return await self._entries.add(
            wallet_id=wallet.id,
            transfer_id=transfer_id,
            entry_type=EntryType.TRANSFER_REFUND,
            amount=total,
            balance_after=new_balance,
        )

    @transactional
    async def credit_recipient(
        self, customer_id: UUID, transfer_id: UUID, amount: Decimal
    ) -> WalletEntry:
        new_balance = await self._wallets.credit(customer_id, amount)
        wallet = await self._wallets.find_by_customer(customer_id)
        assert wallet is not None
        return await self._entries.add(
            wallet_id=wallet.id,
            transfer_id=transfer_id,
            entry_type=EntryType.TRANSFER_CREDIT,
            amount=amount,
            balance_after=new_balance,
        )

    @transactional
    async def credit_fees(
        self, transfer_id: UUID, fee: Decimal
    ) -> WalletEntry:
        new_balance = await self._wallets.credit_fees(fee)
        fees_wallet = await self._wallets.find_fees_wallet()
        assert fees_wallet is not None
        return await self._entries.add(
            wallet_id=fees_wallet.id,
            transfer_id=transfer_id,
            entry_type=EntryType.FEE_INCOME,
            amount=fee,
            balance_after=new_balance,
        )

    @transactional(read_only=True)
    async def get_wallet(self, customer_id: UUID) -> Wallet | None:
        return await self._wallets.find_by_customer(customer_id)

    @transactional(read_only=True)
    async def list_entries(
        self, customer_id: UUID, *, limit: int = 20, after_id: int | None = None
    ) -> list[WalletEntry]:
        wallet = await self._wallets.find_by_customer(customer_id)
        if wallet is None:
            return []
        return await self._entries.list_for_wallet(
            wallet.id, limit=limit, after_id=after_id
        )
