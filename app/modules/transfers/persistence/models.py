from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.base import Base


class TransferModel(Base):
    __tablename__ = "transfers"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default="gen_random_uuid()")
    customer_id: Mapped[UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    recipient_id: Mapped[UUID] = mapped_column(nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(Text, nullable=False, server_default="USD")
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="PENDING")
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    request_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default="now()")
    updated_at: Mapped[datetime] = mapped_column(nullable=False, server_default="now()")

    __table_args__ = (
        CheckConstraint("amount BETWEEN 10 AND 1000", name="amount_range"),
        CheckConstraint("fee >= 2.00", name="fee_minimum"),
        CheckConstraint("total = amount + fee", name="total_equals_amount_plus_fee"),
        CheckConstraint(
            "status IN ('PENDING','PAID','FAILED','CANCELLED')", name="status_valid"
        ),
        CheckConstraint("currency = 'USD'", name="currency_usd"),
        ForeignKeyConstraint(
            ["recipient_id", "customer_id"],
            ["recipients.id", "recipients.customer_id"],
            name="fk_transfers_recipient",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("customer_id", "idempotency_key", name="uq_transfers_customer_idempotency"),
        Index("transfers_customer_created_idx", "customer_id", "created_at", "id", postgresql_ops={}),
        Index("transfers_recipient_created_idx", "recipient_id", "created_at", "id"),
        Index(
            "transfers_pending_created_idx",
            "created_at",
            postgresql_where="status = 'PENDING'",
        ),
    )


class TransferEventModel(Base):
    __tablename__ = "transfer_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transfer_id: Mapped[UUID] = mapped_column(
        ForeignKey("transfers.id", ondelete="RESTRICT"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    to_status: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default="now()")

    __table_args__ = (
        Index("transfer_events_transfer_idx", "transfer_id", "id"),
    )
