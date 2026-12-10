from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.modules.reporting.domain.entities import MonthlySummary
from app.shared.db.transaction import current_session


class SqlSummaryRepository:
    async def get(self, customer_id: UUID, month: date) -> MonthlySummary | None:
        session = current_session()
        result = await session.execute(
            text("""
                SELECT customer_id, month, transfer_count, total_amount, total_fees, updated_at
                FROM customer_monthly_summaries
                WHERE customer_id = :cid AND month = :month
            """),
            {"cid": customer_id, "month": month},
        )
        row = result.first()
        if row is None:
            return None
        return MonthlySummary(
            customer_id=row.customer_id,
            month=row.month,
            transfer_count=row.transfer_count,
            total_amount=row.total_amount,
            total_fees=row.total_fees,
            updated_at=row.updated_at,
        )

    async def upsert(
        self,
        customer_id: UUID,
        month: date,
        *,
        delta_count: int,
        delta_amount: Decimal,
        delta_fees: Decimal,
    ) -> None:
        session = current_session()
        await session.execute(
            text("""
                INSERT INTO customer_monthly_summaries
                    (customer_id, month, transfer_count, total_amount, total_fees, updated_at)
                VALUES (:cid, :month, :dc, :da, :df, now())
                ON CONFLICT (customer_id, month) DO UPDATE SET
                    transfer_count = customer_monthly_summaries.transfer_count + :dc,
                    total_amount   = customer_monthly_summaries.total_amount + :da,
                    total_fees     = customer_monthly_summaries.total_fees + :df,
                    updated_at     = now()
            """),
            {
                "cid": customer_id,
                "month": month,
                "dc": delta_count,
                "da": delta_amount,
                "df": delta_fees,
            },
        )
