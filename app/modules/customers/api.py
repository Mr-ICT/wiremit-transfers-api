"""Public interface of the customers module. Other modules import only this file."""

from app.modules.customers.domain.entities import Customer, Recipient
from app.modules.customers.domain.errors import EmailTaken
from app.modules.customers.domain.ports import CustomerRepository, RecipientRepository

__all__ = [
    "Customer",
    "CustomerRepository",
    "EmailTaken",
    "Recipient",
    "RecipientRepository",
]
