"""Wires repositories into services for FastAPI Depends."""

from typing import Annotated

from fastapi import Depends

from app.modules.customers.domain.ports import CustomerRepository, RecipientRepository
from app.modules.customers.persistence.customer_repository import CustomerRepositoryImpl
from app.modules.customers.persistence.recipient_repository import RecipientRepositoryImpl


def _customer_repo() -> CustomerRepository:
    return CustomerRepositoryImpl()


def _recipient_repo() -> RecipientRepository:
    return RecipientRepositoryImpl()


CustomerRepoDep = Annotated[CustomerRepository, Depends(_customer_repo)]
RecipientRepoDep = Annotated[RecipientRepository, Depends(_recipient_repo)]
