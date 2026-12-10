from datetime import datetime
from uuid import UUID

from sqlalchemy import text

from app.shared.db.transaction import current_session


class SqlRevokedTokenRepository:
    async def revoke(self, jti: UUID, customer_id: UUID, expires_at: datetime) -> None:
        session = current_session()
        await session.execute(
            text(
                "INSERT INTO revoked_tokens (jti, customer_id, expires_at) "
                "VALUES (:jti, :cid, :exp) "
                "ON CONFLICT (jti) DO NOTHING"
            ),
            {"jti": jti, "cid": customer_id, "exp": expires_at},
        )

    async def is_revoked(self, jti: UUID) -> bool:
        session = current_session()
        result = await session.execute(
            text("SELECT 1 FROM revoked_tokens WHERE jti = :jti"),
            {"jti": jti},
        )
        return result.first() is not None
