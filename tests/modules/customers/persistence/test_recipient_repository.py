import pytest

from app.modules.customers.persistence.customer_repository import CustomerRepositoryImpl
from app.modules.customers.persistence.recipient_repository import RecipientRepositoryImpl
from app.shared.db.transaction import transactional
from app.shared.web.pagination import decode_cursor
from tests.support.db import TEST_URL, run_in_test_db

pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(TEST_URL is None, reason="TEST_DATABASE_URL not set"),
]


def test_add_and_belongs_to() -> None:
    @transactional
    async def run():
        customers = CustomerRepositoryImpl()
        recipients = RecipientRepositoryImpl()

        alice = await customers.add("Alice Smith", "alice@test.com")
        bob = await customers.add("Bob Jones", "bob@test.com")

        r = await recipients.add(alice.id, bob.id, "Bob Jones")
        assert r.customer_id == alice.id
        assert r.recipient_customer_id == bob.id

        assert await recipients.belongs_to(r.id, alice.id) is True
        assert await recipients.belongs_to(r.id, bob.id) is False

    run_in_test_db(run)


def test_list_for_customer_with_pagination() -> None:
    @transactional
    async def run():
        customers = CustomerRepositoryImpl()
        recipients = RecipientRepositoryImpl()

        alice = await customers.add("Alice", "alice2@test.com")
        bob = await customers.add("Bob", "bob2@test.com")
        carol = await customers.add("Carol", "carol@test.com")

        await recipients.add(alice.id, bob.id, "Bob")
        await recipients.add(alice.id, carol.id, "Carol")

        page1 = await recipients.list_for_customer(alice.id, limit=1, cursor=None)
        assert len(page1.items) == 1
        assert page1.has_more is True
        assert page1.next_cursor is not None

        cursor = decode_cursor(page1.next_cursor)
        page2 = await recipients.list_for_customer(alice.id, limit=1, cursor=cursor)
        assert len(page2.items) == 1
        assert page2.has_more is False

    run_in_test_db(run)


def test_add_many() -> None:
    @transactional
    async def run():
        customers = CustomerRepositoryImpl()
        recipients = RecipientRepositoryImpl()

        alice = await customers.add("Alice", "alice3@test.com")
        bob = await customers.add("Bob", "bob3@test.com")
        carol = await customers.add("Carol", "carol3@test.com")

        await recipients.add_many([
            (alice.id, bob.id, "Bob"),
            (alice.id, carol.id, "Carol"),
            (bob.id, alice.id, "Alice"),
        ])

        page = await recipients.list_for_customer(alice.id, limit=10, cursor=None)
        assert len(page.items) == 2

        page_bob = await recipients.list_for_customer(bob.id, limit=10, cursor=None)
        assert len(page_bob.items) == 1

    run_in_test_db(run)


def test_find_by_id() -> None:
    @transactional
    async def run():
        customers = CustomerRepositoryImpl()
        recipients = RecipientRepositoryImpl()

        alice = await customers.add("Alice", "alice4@test.com")
        bob = await customers.add("Bob", "bob4@test.com")

        r = await recipients.add(alice.id, bob.id, "Bob")
        found = await recipients.find_by_id(r.id)
        assert found is not None
        assert found.id == r.id
        assert found.full_name == "Bob"

    run_in_test_db(run)
