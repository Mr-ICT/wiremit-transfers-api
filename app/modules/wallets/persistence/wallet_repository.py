from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.modules.wallets.domain.entities import Wallet, WalletKind
from app.modules.wallets.domain.errors import InsufficientFunds
from app.shared.db.transaction import current_session


class SqlWalletRepository:
    async def create_customer_wallet(
        self, customer_id: UUID, starting_balance: Decimal
    ) -> Wallet:
        session = current_session()
        result = await session.execute(
            text("""
                INSERT INTO wallets (customer_id, kind, balance, currency, created_at, updated_at)
                VALUES (:customer_id, 'CUSTOMER', :balance, 'USD', now(), now())
                RETURNING id, customer_id, kind, balance, currency, created_at, updated_at
            """),
            {"customer_id": customer_id, "balance": starting_balance},
        )
        row = result.one()
        return _to_entity(row)

    async def find_by_customer(self, customer_id: UUID) -> Wallet | None:
        session = current_session()
        result = await session.execute(
            text("""
                SELECT id, customer_id, kind, balance, currency, created_at, updated_at
                FROM wallets
                WHERE customer_id = :customer_id
            """),
            {"customer_id": customer_id},
        )
        row = result.first()
        return _to_entity(row) if row else None

    async def hold(self, customer_id: UUID, total: Decimal) -> Decimal:
        session = current_session()
        result = await session.execute(
            text("""
                UPDATE wallets
                SET balance = balance - :total, updated_at = now()
                WHERE customer_id = :customer_id AND balance >= :total
                RETURNING balance
            """),
            {"customer_id": customer_id, "total": total},
        )
        row = result.first()
        if row is None:
            raise InsufficientFunds()
        return row.balance

    async def credit(self, customer_id: UUID, amount: Decimal) -> Decimal:
        session = current_session()
        result = await session.execute(
            text("""
                UPDATE wallets
                SET balance = balance + :amount, updated_at = now()
                WHERE customer_id = :customer_id
                RETURNING balance
            """),
            {"customer_id": customer_id, "amount": amount},
        )
        return result.one().balance

    async def find_fees_wallet(self) -> Wallet | None:
        session = current_session()
        result = await session.execute(
            text("SELECT id, customer_id, kind, balance, currency, created_at, updated_at FROM wallets WHERE kind = 'FEES'")
        )
        row = result.first()
        return _to_entity(row) if row else None

    async def credit_fees(self, amount: Decimal) -> Decimal:
        session = current_session()
        result = await session.execute(
            text("""
                UPDATE wallets
                SET balance = balance + :amount, updated_at = now()
                WHERE kind = 'FEES'
                RETURNING balance
            """),
            {"amount": amount},
        )
        return result.one().balance

    async def ensure_fees_wallet(self) -> Wallet:
        session = current_session()
        result = await session.execute(
            text("""
                INSERT INTO wallets (customer_id, kind, balance, currency, created_at, updated_at)
                VALUES (NULL, 'FEES', 0.00, 'USD', now(), now())
                ON CONFLICT (kind) WHERE kind = 'FEES' DO NOTHING
                RETURNING id, customer_id, kind, balance, currency, created_at, updated_at
            """)
        )
        row = result.first()
        if row is not None:
            return _to_entity(row)
        result2 = await session.execute(
            text("SELECT id, customer_id, kind, balance, currency, created_at, updated_at FROM wallets WHERE kind = 'FEES'")
        )
        return _to_entity(result2.one())


def _to_entity(row) -> Wallet:
    return Wallet(
        id=row.id,
        customer_id=row.customer_id,
        kind=WalletKind(row.kind),
        balance=row.balance,
        currency=row.currency,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
