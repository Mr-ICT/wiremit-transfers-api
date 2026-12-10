from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.modules.wallets.domain.entities import EntryType, WalletEntry
from app.shared.db.transaction import current_session


class SqlWalletEntryRepository:
    async def add(
        self,
        wallet_id: UUID,
        transfer_id: UUID | None,
        entry_type: EntryType,
        amount: Decimal,
        balance_after: Decimal,
    ) -> WalletEntry:
        session = current_session()
        result = await session.execute(
            text("""
                INSERT INTO wallet_entries (wallet_id, transfer_id, entry_type, amount, balance_after, created_at)
                VALUES (:wallet_id, :transfer_id, :entry_type, :amount, :balance_after, now())
                RETURNING id, wallet_id, transfer_id, entry_type, amount, balance_after, created_at
            """),
            {
                "wallet_id": wallet_id,
                "transfer_id": transfer_id,
                "entry_type": str(entry_type),
                "amount": amount,
                "balance_after": balance_after,
            },
        )
        row = result.one()
        return _to_entity(row)

    async def list_for_wallet(
        self, wallet_id: UUID, *, limit: int = 20, after_id: int | None = None
    ) -> list[WalletEntry]:
        session = current_session()
        if after_id is not None:
            result = await session.execute(
                text("""
                    SELECT id, wallet_id, transfer_id, entry_type, amount, balance_after, created_at
                    FROM wallet_entries
                    WHERE wallet_id = :wallet_id AND id < :after_id
                    ORDER BY id DESC
                    LIMIT :limit
                """),
                {"wallet_id": wallet_id, "after_id": after_id, "limit": limit},
            )
        else:
            result = await session.execute(
                text("""
                    SELECT id, wallet_id, transfer_id, entry_type, amount, balance_after, created_at
                    FROM wallet_entries
                    WHERE wallet_id = :wallet_id
                    ORDER BY id DESC
                    LIMIT :limit
                """),
                {"wallet_id": wallet_id, "limit": limit},
            )
        return [_to_entity(row) for row in result.all()]


def _to_entity(row) -> WalletEntry:
    return WalletEntry(
        id=row.id,
        wallet_id=row.wallet_id,
        transfer_id=row.transfer_id,
        entry_type=EntryType(row.entry_type),
        amount=row.amount,
        balance_after=row.balance_after,
        created_at=row.created_at,
    )
