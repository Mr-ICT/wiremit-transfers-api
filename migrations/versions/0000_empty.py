"""empty starting point; the schema arrives in 0001_baseline

Revision ID: 0000_empty
Revises:
Create Date: 2026-12-09
"""

from collections.abc import Sequence

revision: str = "0000_empty"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
