from app.shared.kernel.errors import (
    DEFAULT_MESSAGES,
    AppError,
    ErrorCode,
    FieldErrorCode,
    FieldIssue,
    ServiceUnavailable,
    Unauthenticated,
)


def test_every_code_has_a_default_message_ending_with_a_full_stop() -> None:
    for code in ErrorCode:
        assert DEFAULT_MESSAGES[code].endswith(".")


def test_error_uses_default_message() -> None:
    error = ServiceUnavailable()
    assert error.code is ErrorCode.SERVICE_UNAVAILABLE
    assert error.message == DEFAULT_MESSAGES[ErrorCode.SERVICE_UNAVAILABLE]
    assert error.field_errors == []
    assert isinstance(error, AppError)


def test_error_accepts_a_specific_message() -> None:
    assert ServiceUnavailable("Try later.").message == "Try later."


def test_error_carries_field_errors() -> None:
    issue = FieldIssue(
        field="Idempotency-Key",
        location="header",
        code=FieldErrorCode.REQUIRED,
        message="Idempotency-Key is required.",
    )
    error = Unauthenticated(field_errors=[issue])
    assert error.code is ErrorCode.UNAUTHENTICATED
    assert error.field_errors == [issue]
