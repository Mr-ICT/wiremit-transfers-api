"""Error codes and default messages. No HTTP here: statuses live in the web layer.

The catalog grows as features land; a code's meaning never changes once published.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


DEFAULT_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.SERVICE_UNAVAILABLE: (
        "The service is temporarily unavailable. Please try again shortly."
    ),
}


class AppError(Exception):
    """Base for every error the API reports with a catalog code."""

    code: ErrorCode

    def __init__(self, message: str | None = None) -> None:
        self.message = message or DEFAULT_MESSAGES[self.code]
        super().__init__(self.message)


class ServiceUnavailable(AppError):
    code = ErrorCode.SERVICE_UNAVAILABLE
