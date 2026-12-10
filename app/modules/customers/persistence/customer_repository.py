from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.modules.customers.domain.entities import Customer
from app.modules.customers.domain.errors import EmailTaken
from app.modules.customers.persistence.models import CustomerModel
from app.shared.db.transaction import current_session


def _to_entity(row: CustomerModel) -> Customer:
    return Customer(id=row.id, full_name=row.full_name, email=row.email, created_at=row.created_at)


class CustomerRepositoryImpl:
    async def add(self, full_name: str, email: str) -> Customer:
        session = current_session()
        model = CustomerModel(full_name=full_name, email=email)
        session.add(model)
        try:
            await session.flush()
        except IntegrityError as exc:
            if "customers_email_lower_idx" in str(exc):
                raise EmailTaken() from exc
            raise
        return _to_entity(model)

    async def find_by_id(self, customer_id: UUID) -> Customer | None:
        session = current_session()
        model = await session.get(CustomerModel, customer_id)
        return _to_entity(model) if model else None

    async def find_by_email(self, email: str) -> Customer | None:
        session = current_session()
        stmt = select(CustomerModel).where(func.lower(CustomerModel.email) == email.lower())
        model = (await session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model else None

    async def exists(self, customer_id: UUID) -> bool:
        session = current_session()
        stmt = select(CustomerModel.id).where(CustomerModel.id == customer_id)
        return (await session.execute(stmt)).scalar_one_or_none() is not None

    async def list_all_ids(self) -> list[UUID]:
        session = current_session()
        stmt = select(CustomerModel.id).order_by(CustomerModel.created_at)
        return list((await session.execute(stmt)).scalars())
