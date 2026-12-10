from app.shared.kernel.errors import AppError, ErrorCode


class EmailTaken(AppError):
    code = ErrorCode.EMAIL_TAKEN
