from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from app.modules.transfers.domain.entities import (
    FINAL_STATUSES,
    Transfer,
    TransferEvent,
    TransferStatus,
)


def _transfer(status: TransferStatus = TransferStatus.PENDING) -> Transfer:
    return Transfer(
        id=uuid4(),
        customer_id=uuid4(),
        recipient_id=uuid4(),
        amount=Decimal("100.00"),
        fee=Decimal("3.00"),
        total=Decimal("103.00"),
        currency="USD",
        status=status,
        idempotency_key="key-1",
        request_hash="abc123",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


class TestTransferStatus:
    def test_pending_is_not_final(self) -> None:
        assert TransferStatus.PENDING not in FINAL_STATUSES

    def test_paid_is_final(self) -> None:
        assert TransferStatus.PAID in FINAL_STATUSES

    def test_failed_is_final(self) -> None:
        assert TransferStatus.FAILED in FINAL_STATUSES

    def test_cancelled_is_final(self) -> None:
        assert TransferStatus.CANCELLED in FINAL_STATUSES

    def test_all_statuses_accounted_for(self) -> None:
        assert len(TransferStatus) == 4
        assert len(FINAL_STATUSES) == 3


class TestTransferEntity:
    def test_total_equals_amount_plus_fee(self) -> None:
        t = _transfer()
        assert t.total == t.amount + t.fee

    def test_frozen_dataclass(self) -> None:
        t = _transfer()
        try:
            t.status = TransferStatus.PAID  # type: ignore[misc]
            assert False, "Should be frozen"
        except AttributeError:
            pass


class TestTransferEvent:
    def test_initial_event_has_null_from_status(self) -> None:
        event = TransferEvent(
            id=1,
            transfer_id=uuid4(),
            from_status=None,
            to_status=TransferStatus.PENDING,
            reason=None,
            created_at=datetime.now(UTC),
        )
        assert event.from_status is None
        assert event.to_status == TransferStatus.PENDING

    def test_transition_event(self) -> None:
        event = TransferEvent(
            id=2,
            transfer_id=uuid4(),
            from_status=TransferStatus.PENDING,
            to_status=TransferStatus.CANCELLED,
            reason="Customer requested cancellation.",
            created_at=datetime.now(UTC),
        )
        assert event.from_status == TransferStatus.PENDING
        assert event.to_status == TransferStatus.CANCELLED
        assert event.reason == "Customer requested cancellation."
