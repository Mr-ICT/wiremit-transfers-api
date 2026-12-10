from uuid import UUID

from sqlalchemy import insert, select, tuple_

from app.modules.customers.domain.entities import Recipient
from app.modules.customers.persistence.models import RecipientModel
from app.shared.db.transaction import current_session
from app.shared.web.pagination import Cursor, CursorPage


def _to_entity(row: RecipientModel) -> Recipient:
    return Recipient(
        id=row.id,
        customer_id=row.customer_id,
        recipient_customer_id=row.recipient_customer_id,
        full_name=row.full_name,
        created_at=row.created_at,
    )


class RecipientRepositoryImpl:
    async def add(self, customer_id: UUID, recipient_customer_id: UUID, full_name: str) -> Recipient:
        session = current_session()
        model = RecipientModel(
            customer_id=customer_id,
            recipient_customer_id=recipient_customer_id,
            full_name=full_name,
        )
        session.add(model)
        await session.flush()
        return _to_entity(model)

    async def add_many(self, rows: list[tuple[UUID, UUID, str]]) -> None:
        if not rows:
            return
        session = current_session()
        await session.execute(
            insert(RecipientModel),
            [
                {"customer_id": cid, "recipient_customer_id": rcid, "full_name": name}
                for cid, rcid, name in rows
            ],
        )

    async def find_by_id(self, recipient_id: UUID) -> Recipient | None:
        session = current_session()
        model = await session.get(RecipientModel, recipient_id)
        return _to_entity(model) if model else None

    async def belongs_to(self, recipient_id: UUID, customer_id: UUID) -> bool:
        session = current_session()
        stmt = select(RecipientModel.id).where(
            RecipientModel.id == recipient_id,
            RecipientModel.customer_id == customer_id,
        )
        return (await session.execute(stmt)).scalar_one_or_none() is not None

    async def list_for_customer(
        self, customer_id: UUID, limit: int, cursor: Cursor | None,
    ) -> CursorPage[Recipient]:
        session = current_session()
        stmt = (
            select(RecipientModel)
            .where(RecipientModel.customer_id == customer_id)
            .order_by(RecipientModel.created_at.desc(), RecipientModel.id.desc())
            .limit(limit + 1)
        )
        if cursor:
            stmt = stmt.where(
                tuple_(RecipientModel.created_at, RecipientModel.id)
                < tuple_(cursor.created_at, cursor.id)
            )
        rows = list((await session.execute(stmt)).scalars())
        entities = [_to_entity(r) for r in rows]
        return CursorPage.from_rows(
            entities, limit, position=lambda r: (r.created_at, r.id),
        )
