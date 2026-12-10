"""Wires repositories into services for FastAPI Depends."""

from typing import Annotated

from fastapi import Depends

from app.modules.customers.domain.ports import CustomerRepository, RecipientRepository
from app.modules.customers.persistence.customer_repository import CustomerRepositoryImpl
from app.modules.customers.persistence.recipient_repository import RecipientRepositoryImpl
from app.modules.customers.service.customer_service import CustomerService
from app.modules.wallets.api import wallet_service


def _customer_repo() -> CustomerRepository:
    return CustomerRepositoryImpl()


def _recipient_repo() -> RecipientRepository:
    return RecipientRepositoryImpl()


def _customer_service() -> CustomerService:
    return CustomerService(
        customers=CustomerRepositoryImpl(),
        wallets=wallet_service(),
    )


CustomerRepoDep = Annotated[CustomerRepository, Depends(_customer_repo)]
RecipientRepoDep = Annotated[RecipientRepository, Depends(_recipient_repo)]
CustomerServiceDep = Annotated[CustomerService, Depends(_customer_service)]
