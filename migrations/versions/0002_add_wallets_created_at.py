"""add wallets.created_at column

Revision ID: 0002_add_wallets_created_at
Revises: 0001_baseline
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_add_wallets_created_at"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'wallets' AND column_name = 'created_at'"
    ))
    if result.fetchone() is None:
        op.add_column(
            "wallets",
            sa.Column(
                "created_at",
                sa.TIMESTAMP(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
        )


def downgrade() -> None:
    op.drop_column("wallets", "created_at")
