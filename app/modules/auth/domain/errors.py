from app.shared.kernel.errors import AppError, ErrorCode


class InvalidCredentials(AppError):
    code = ErrorCode.INVALID_CREDENTIALS


class EmailTaken(AppError):
    code = ErrorCode.EMAIL_TAKEN


class Forbidden(AppError):
    code = ErrorCode.FORBIDDEN
