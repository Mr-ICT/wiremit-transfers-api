from app.shared.kernel.errors import AppError, ErrorCode


class InsufficientFunds(AppError):
    code = ErrorCode.INSUFFICIENT_FUNDS
