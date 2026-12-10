from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.base import Base


class CustomerModel(Base):
    __tablename__ = "customers"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default="gen_random_uuid()")
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default="now()")

    recipients: Mapped[list["RecipientModel"]] = relationship(
        back_populates="owner",
        foreign_keys="RecipientModel.customer_id",
        lazy="raise",
    )

    __table_args__ = (
        CheckConstraint("length(trim(full_name)) > 0", name="full_name_not_blank"),
        Index("customers_email_lower_idx", "email", unique=True, postgresql_ops={"email": "text_pattern_ops"}),
    )


class RecipientModel(Base):
    __tablename__ = "recipients"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default="gen_random_uuid()")
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    recipient_customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default="now()")

    owner: Mapped[CustomerModel] = relationship(
        back_populates="recipients",
        foreign_keys=[customer_id],
        lazy="raise",
    )

    __table_args__ = (
        CheckConstraint("customer_id <> recipient_customer_id", name="no_self_recipient"),
        UniqueConstraint("customer_id", "recipient_customer_id", name="uq_recipients_customer_recipient"),
        UniqueConstraint("id", "customer_id", name="uq_recipients_id_customer"),
        Index("recipients_recipient_customer_idx", "recipient_customer_id"),
    )
