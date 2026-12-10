"""Public interface of the customers module. Other modules import only this file."""

from app.modules.customers.domain.entities import Customer, Recipient
from app.modules.customers.domain.errors import EmailTaken
from app.modules.customers.domain.ports import CustomerRepository, RecipientRepository
from app.modules.customers.persistence.customer_repository import CustomerRepositoryImpl
from app.modules.customers.persistence.recipient_repository import RecipientRepositoryImpl


def customer_repository() -> CustomerRepository:
    return CustomerRepositoryImpl()


def recipient_repository() -> RecipientRepository:
    return RecipientRepositoryImpl()


__all__ = [
    "Customer",
    "CustomerRepository",
    "EmailTaken",
    "Recipient",
    "RecipientRepository",
    "customer_repository",
    "recipient_repository",
]
