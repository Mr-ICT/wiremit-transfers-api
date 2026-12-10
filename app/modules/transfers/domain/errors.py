from app.shared.kernel.errors import AppError, ErrorCode

from .entities import TransferStatus


class TransferNotFound(AppError):
    code = ErrorCode.TRANSFER_NOT_FOUND


class TransferNotCancellable(AppError):
    code = ErrorCode.TRANSFER_NOT_CANCELLABLE

    def __init__(self, current: TransferStatus) -> None:
        super().__init__(f"Only PENDING transfers can be cancelled; this one is {current.value}.")


class RecipientNotOwned(AppError):
    code = ErrorCode.RECIPIENT_NOT_OWNED


class IdempotencyKeyRequired(AppError):
    code = ErrorCode.IDEMPOTENCY_KEY_REQUIRED


class IdempotencyKeyReused(AppError):
    code = ErrorCode.IDEMPOTENCY_KEY_REUSED


class InsufficientFunds(AppError):
    code = ErrorCode.INSUFFICIENT_FUNDS
