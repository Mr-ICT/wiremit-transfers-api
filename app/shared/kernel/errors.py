"""Error codes and default messages. No HTTP here: statuses live in the web layer.

Codes are part of the public contract: a code's meaning never changes, and new codes are only
added. Every code needs a default message here and a status in app/shared/web/error_catalog.py.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal


class ErrorCode(StrEnum):
    VALIDATION_FAILED = "VALIDATION_FAILED"
    INVALID_CURSOR = "INVALID_CURSOR"
    RECIPIENT_NOT_OWNED = "RECIPIENT_NOT_OWNED"
    IDEMPOTENCY_KEY_REQUIRED = "IDEMPOTENCY_KEY_REQUIRED"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    FORBIDDEN = "FORBIDDEN"
    TRANSFER_NOT_FOUND = "TRANSFER_NOT_FOUND"
    ROUTE_NOT_FOUND = "ROUTE_NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    EMAIL_TAKEN = "EMAIL_TAKEN"
    IDEMPOTENCY_KEY_REUSED = "IDEMPOTENCY_KEY_REUSED"
    INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
    TRANSFER_NOT_CANCELLABLE = "TRANSFER_NOT_CANCELLABLE"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


DEFAULT_MESSAGES: Mapping[ErrorCode, str] = {
    ErrorCode.VALIDATION_FAILED: "The request is not valid. Check the listed fields.",
    ErrorCode.INVALID_CURSOR: "The cursor is not valid. Start again from the first page.",
    ErrorCode.RECIPIENT_NOT_OWNED: (
        "That recipient is not available. Choose a recipient from your list."
    ),
    ErrorCode.IDEMPOTENCY_KEY_REQUIRED: (
        "The Idempotency-Key header is required. Send a new UUID for each transfer."
    ),
    ErrorCode.UNAUTHENTICATED: "You are not logged in or your session has ended. Log in again.",
    ErrorCode.INVALID_CREDENTIALS: "The email or password is incorrect.",
    ErrorCode.FORBIDDEN: "You can only access your own account.",
    ErrorCode.TRANSFER_NOT_FOUND: "The transfer was not found.",
    ErrorCode.ROUTE_NOT_FOUND: "No endpoint matches this path. Check the URL.",
    ErrorCode.METHOD_NOT_ALLOWED: "This endpoint does not accept that HTTP method.",
    ErrorCode.EMAIL_TAKEN: "An account with this email already exists. Log in instead.",
    ErrorCode.IDEMPOTENCY_KEY_REUSED: (
        "This Idempotency-Key was already used for a different request. "
        "Use a new key for a new transfer."
    ),
    ErrorCode.INSUFFICIENT_FUNDS: "Your wallet balance is too low for this amount plus the fee.",
    ErrorCode.TRANSFER_NOT_CANCELLABLE: "Only PENDING transfers can be cancelled.",
    ErrorCode.PAYLOAD_TOO_LARGE: "The request body is larger than 16 KB.",
    ErrorCode.INTERNAL_ERROR: (
        "Something went wrong on our side. Quote the request id if you contact support."
    ),
    ErrorCode.SERVICE_UNAVAILABLE: (
        "The service is temporarily unavailable. Please try again shortly."
    ),
}


class FieldErrorCode(StrEnum):
    """Code of one field-level problem inside the errors list."""

    REQUIRED = "REQUIRED"
    INVALID_FORMAT = "INVALID_FORMAT"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    TOO_MANY_DECIMALS = "TOO_MANY_DECIMALS"
    TOO_SHORT = "TOO_SHORT"
    TOO_LONG = "TOO_LONG"
    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    INVALID_VALUE = "INVALID_VALUE"
    MALFORMED_JSON = "MALFORMED_JSON"


FieldLocation = Literal["body", "query", "path", "header"]


@dataclass(frozen=True, slots=True)
class FieldIssue:
    """One problem with one input field; the web layer turns it into a FieldError."""

    field: str
    location: FieldLocation
    code: FieldErrorCode
    message: str
    context: Mapping[str, Any] = field(default_factory=dict)


class AppError(Exception):
    """Base for every error the API reports with a catalog code."""

    code: ErrorCode

    def __init__(
        self, message: str | None = None, *, field_errors: Sequence[FieldIssue] = ()
    ) -> None:
        self.message = message or DEFAULT_MESSAGES[self.code]
        self.field_errors = list(field_errors)
        super().__init__(self.message)


class Unauthenticated(AppError):
    """No token, bad signature, expired, or revoked. Raised by the auth dependency."""

    code = ErrorCode.UNAUTHENTICATED


class Forbidden(AppError):
    code = ErrorCode.FORBIDDEN


class ServiceUnavailable(AppError):
    code = ErrorCode.SERVICE_UNAVAILABLE
