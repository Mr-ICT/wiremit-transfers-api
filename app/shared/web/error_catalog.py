"""Error code -> HTTP status. The only place a status is attached to a code.

Services and domain code raise AppError subclasses that carry only a code; the exception handlers
look the status up here. docs/api-contract.md prints the same table (a test keeps them in step).
"""

from collections.abc import Mapping

from app.shared.kernel.errors import DEFAULT_MESSAGES, ErrorCode

ERROR_STATUS: Mapping[ErrorCode, int] = {
    ErrorCode.VALIDATION_FAILED: 400,
    ErrorCode.INVALID_CURSOR: 400,
    ErrorCode.RECIPIENT_NOT_OWNED: 400,
    ErrorCode.IDEMPOTENCY_KEY_REQUIRED: 400,
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.INVALID_CREDENTIALS: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.TRANSFER_NOT_FOUND: 404,
    ErrorCode.ROUTE_NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.EMAIL_TAKEN: 409,
    ErrorCode.IDEMPOTENCY_KEY_REUSED: 409,
    ErrorCode.INSUFFICIENT_FUNDS: 409,
    ErrorCode.TRANSFER_NOT_CANCELLABLE: 409,
    ErrorCode.PAYLOAD_TOO_LARGE: 413,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.SERVICE_UNAVAILABLE: 503,
}


def status_for(code: ErrorCode) -> int:
    return ERROR_STATUS[code]


def docs_url(code: ErrorCode) -> str:
    """Anchor of the code's row in the catalog printed into the OpenAPI description."""
    return f"/docs#errors-{code.lower()}"


def catalog_markdown() -> str:
    """The catalog as a Markdown table, for the OpenAPI description shown at /docs."""
    rows = [
        f'| <a id="errors-{code.lower()}"></a>`{code}` | {ERROR_STATUS[code]} '
        f"| {DEFAULT_MESSAGES[code]} |"
        for code in ErrorCode
    ]
    return "\n".join(
        [
            "## Errors",
            "",
            "Every error uses the response envelope with `error: true`. Switch on `code`, never on",
            "`message`. Codes never change meaning; new codes may be added.",
            "",
            "| Code | HTTP | Default message |",
            "| --- | --- | --- |",
            *rows,
        ]
    )
