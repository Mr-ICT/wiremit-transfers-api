from app.modules.transfers.domain.entities import TransferStatus
from app.modules.transfers.domain.errors import (
    IdempotencyKeyRequired,
    IdempotencyKeyReused,
    RecipientNotOwned,
    TransferNotCancellable,
    TransferNotFound,
)
from app.shared.kernel.errors import ErrorCode


class TestTransferErrors:
    def test_not_cancellable_includes_current_status(self) -> None:
        err = TransferNotCancellable(TransferStatus.PAID)
        assert "PAID" in err.message
        assert err.code == ErrorCode.TRANSFER_NOT_CANCELLABLE

    def test_not_cancellable_with_failed(self) -> None:
        err = TransferNotCancellable(TransferStatus.FAILED)
        assert "FAILED" in err.message

    def test_not_found_code(self) -> None:
        err = TransferNotFound()
        assert err.code == ErrorCode.TRANSFER_NOT_FOUND

    def test_recipient_not_owned_code(self) -> None:
        err = RecipientNotOwned()
        assert err.code == ErrorCode.RECIPIENT_NOT_OWNED

    def test_idempotency_key_required_code(self) -> None:
        err = IdempotencyKeyRequired()
        assert err.code == ErrorCode.IDEMPOTENCY_KEY_REQUIRED

    def test_idempotency_key_reused_code(self) -> None:
        err = IdempotencyKeyReused()
        assert err.code == ErrorCode.IDEMPOTENCY_KEY_REUSED
