from uuid import uuid4

import pytest

from app.modules.customers.domain.errors import EmailTaken
from app.modules.customers.persistence.customer_repository import CustomerRepositoryImpl
from app.shared.db.transaction import transactional
from tests.support.db import TEST_URL, run_in_test_db

pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(TEST_URL is None, reason="TEST_DATABASE_URL not set"),
]


def test_add_and_find_by_id() -> None:
    @transactional
    async def run():
        repo = CustomerRepositoryImpl()
        customer = await repo.add("Alice Smith", "alice@example.com")

        assert customer.full_name == "Alice Smith"
        assert customer.email == "alice@example.com"
        assert customer.id is not None

        found = await repo.find_by_id(customer.id)
        assert found is not None
        assert found.id == customer.id
        assert found.full_name == "Alice Smith"

    run_in_test_db(run)


def test_find_by_email_case_insensitive() -> None:
    @transactional
    async def run():
        repo = CustomerRepositoryImpl()
        await repo.add("Bob Jones", "Bob@Example.COM")

        found = await repo.find_by_email("bob@example.com")
        assert found is not None
        assert found.full_name == "Bob Jones"

    run_in_test_db(run)


def test_duplicate_email_raises_email_taken() -> None:
    @transactional
    async def run():
        repo = CustomerRepositoryImpl()
        await repo.add("First", "dup@example.com")
        with pytest.raises(EmailTaken):
            await repo.add("Second", "DUP@example.com")

    run_in_test_db(run)


def test_exists_returns_false_for_unknown_id() -> None:
    @transactional
    async def run():
        repo = CustomerRepositoryImpl()
        assert await repo.exists(uuid4()) is False

    run_in_test_db(run)


def test_list_all_ids() -> None:
    @transactional
    async def run():
        repo = CustomerRepositoryImpl()
        c1 = await repo.add("One", "one@example.com")
        c2 = await repo.add("Two", "two@example.com")

        ids = await repo.list_all_ids()
        assert c1.id in ids
        assert c2.id in ids

    run_in_test_db(run)


def test_find_by_id_returns_none_for_missing() -> None:
    @transactional
    async def run():
        repo = CustomerRepositoryImpl()
        assert await repo.find_by_id(uuid4()) is None

    run_in_test_db(run)
