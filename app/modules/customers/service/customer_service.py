from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.modules.customers.domain.entities import Customer
from app.modules.customers.domain.ports import CustomerRepository
from app.modules.wallets.api import WalletService
from app.shared.db.transaction import current_session, transactional


@dataclass(frozen=True, slots=True)
class RecipientRow:
    id: UUID
    recipient_customer_id: UUID
    full_name: str
    email: str
    created_at: object


class CustomerService:
    def __init__(
        self,
        customers: CustomerRepository,
        wallets: WalletService,
    ) -> None:
        self._customers = customers
        self._wallets = wallets

    @transactional(read_only=True)
    async def get_me(self, customer_id: UUID) -> tuple[Customer | None, Decimal]:
        customer = await self._customers.find_by_id(customer_id)
        if customer is None:
            return None, Decimal("0.00")
        wallet = await self._wallets.get_wallet(customer_id)
        balance = wallet.balance if wallet else Decimal("0.00")
        return customer, balance

    @transactional(read_only=True)
    async def list_recipients(
        self,
        customer_id: UUID,
        *,
        q: str | None = None,
        limit: int = 20,
        cursor_ts: object | None = None,
        cursor_id: UUID | None = None,
    ) -> list[RecipientRow]:
        session = current_session()
        params: dict = {
            "customer_id": customer_id,
            "limit": limit + 1,
        }

        where_clauses = ["r.customer_id = :customer_id"]
        if q:
            where_clauses.append("r.full_name ILIKE :q_pattern")
            params["q_pattern"] = f"%{q}%"

        if cursor_ts is not None and cursor_id is not None:
            where_clauses.append(
                "(r.created_at, r.id) < (:cursor_ts, :cursor_id)"
            )
            params["cursor_ts"] = cursor_ts
            params["cursor_id"] = cursor_id

        where_sql = " AND ".join(where_clauses)
        result = await session.execute(
            text(f"""
                SELECT r.id, r.recipient_customer_id, r.full_name,
                       c.email, r.created_at
                FROM recipients r
                JOIN customers c ON c.id = r.recipient_customer_id
                WHERE {where_sql}
                ORDER BY r.created_at DESC, r.id DESC
                LIMIT :limit
            """),
            params,
        )
        return [
            RecipientRow(
                id=row.id,
                recipient_customer_id=row.recipient_customer_id,
                full_name=row.full_name,
                email=row.email,
                created_at=row.created_at,
            )
            for row in result.all()
        ]
