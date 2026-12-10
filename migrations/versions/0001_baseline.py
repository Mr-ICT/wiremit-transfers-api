"""baseline schema from db/schema.sql

Revision ID: 0001_baseline
Revises: 0000_empty
Create Date: 2026-12-09
"""

from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0001_baseline"
down_revision: str = "0000_empty"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SCHEMA = Path(__file__).resolve().parents[2] / "db" / "schema.sql"


def upgrade() -> None:
    sql = _SCHEMA.read_text(encoding="utf-8")
    for statement in sql.split(";"):
        statement = statement.strip()
        if statement:
            op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS customer_monthly_summaries CASCADE")
    op.execute("DROP TABLE IF EXISTS processed_events CASCADE")
    op.execute("DROP TABLE IF EXISTS wallet_entries CASCADE")
    op.execute("DROP TABLE IF EXISTS wallets CASCADE")
    op.execute("DROP TABLE IF EXISTS outbox CASCADE")
    op.execute("DROP TABLE IF EXISTS transfer_events CASCADE")
    op.execute("DROP TABLE IF EXISTS transfers CASCADE")
    op.execute("DROP TABLE IF EXISTS revoked_tokens CASCADE")
    op.execute("DROP TABLE IF EXISTS credentials CASCADE")
    op.execute("DROP TABLE IF EXISTS recipients CASCADE")
    op.execute("DROP TABLE IF EXISTS customers CASCADE")
