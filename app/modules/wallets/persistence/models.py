from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.base import Base, uuid_pk


class WalletModel(Base):
    __tablename__ = "wallets"

    id: Mapped[UUID] = uuid_pk()
    customer_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("customers.id"), unique=True, nullable=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    balance: Mapped[Decimal] = mapped_column(
        Numeric(precision=14, scale=2), nullable=False, default=Decimal("0.00")
    )
    currency: Mapped[str] = mapped_column(Text, nullable=False, default="USD")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint("balance >= 0", name="wallets_balance_non_negative"),
        CheckConstraint(
            "(kind = 'CUSTOMER') = (customer_id IS NOT NULL)",
            name="wallets_customer_or_fees",
        ),
    )


class WalletEntryModel(Base):
    __tablename__ = "wallet_entries"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    wallet_id: Mapped[UUID] = mapped_column(ForeignKey("wallets.id"), nullable=False)
    transfer_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("transfers.id"), nullable=True
    )
    entry_type: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(precision=14, scale=2), nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(Numeric(precision=14, scale=2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        UniqueConstraint("wallet_id", "transfer_id", "entry_type", name="wallet_entries_unique"),
        CheckConstraint(
            "(entry_type = 'WELCOME_CREDIT') = (transfer_id IS NULL)",
            name="wallet_entries_welcome_no_transfer",
        ),
    )
