from uuid import UUID

from sqlalchemy import text

from app.shared.db.transaction import current_session


class SqlCredentialRepository:
    async def insert(self, customer_id: UUID, password_hash: str) -> None:
        session = current_session()
        await session.execute(
            text(
                "INSERT INTO credentials (customer_id, password_hash) "
                "VALUES (:cid, :hash)"
            ),
            {"cid": customer_id, "hash": password_hash},
        )

    async def find_hash(self, customer_id: UUID) -> str | None:
        session = current_session()
        result = await session.execute(
            text("SELECT password_hash FROM credentials WHERE customer_id = :cid"),
            {"cid": customer_id},
        )
        row = result.scalars().first()
        return row
