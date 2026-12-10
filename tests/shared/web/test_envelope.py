from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.shared.web.envelope import (
    ApiErrorResponse,
    ApiListResponse,
    ApiResponse,
    CamelModel,
    ErrorMeta,
    FieldError,
    Meta,
    Pagination,
    SuccessCode,
    UtcDateTime,
    to_utc_z,
)

ENVELOPE_KEYS = ["error", "status", "code", "message", "data", "errors", "meta"]
WHEN = datetime(2026, 12, 9, 10, 15, tzinfo=UTC)


class Item(CamelModel):
    item_id: str
    created_at: UtcDateTime


def test_single_envelope_has_exactly_the_documented_keys() -> None:
    body = ApiResponse[Item](
        status=201,
        code=SuccessCode.CREATED,
        message="Item created.",
        data=Item(item_id="a", created_at=WHEN),
        meta=Meta(request_id="req_7Hq2kL9x", timestamp=WHEN),
    ).model_dump(mode="json")

    assert list(body) == ENVELOPE_KEYS
    assert body == {
        "error": False,
        "status": 201,
        "code": "CREATED",
        "message": "Item created.",
        "data": {"itemId": "a", "createdAt": "2026-12-09T10:15:00Z"},
        "errors": [],
        "meta": {"requestId": "req_7Hq2kL9x", "timestamp": "2026-12-09T10:15:00Z"},
    }


def test_list_envelope_adds_pagination_after_data() -> None:
    body = ApiListResponse[Item](
        status=200,
        code=SuccessCode.OK,
        message="0 items returned.",
        data=[],
        pagination=Pagination(limit=20, count=0, has_more=False, next_cursor=None),
        meta=Meta(request_id="req_1", timestamp=WHEN),
    ).model_dump(mode="json")

    assert list(body) == [*ENVELOPE_KEYS[:5], "pagination", *ENVELOPE_KEYS[5:]]
    assert body["pagination"] == {"limit": 20, "count": 0, "hasMore": False, "nextCursor": None}


def test_success_envelope_cannot_claim_error() -> None:
    with pytest.raises(ValidationError):
        ApiResponse[int](
            error=True,  # type: ignore[arg-type]
            status=200,
            code=SuccessCode.OK,
            message="x",
            data=1,
            meta=Meta(request_id="r", timestamp=WHEN),
        )


def test_success_code_rejects_error_codes() -> None:
    with pytest.raises(ValidationError):
        ApiResponse[int](
            status=200,
            code="TRANSFER_NOT_FOUND",  # type: ignore[arg-type]
            message="x",
            data=1,
            meta=Meta(request_id="r", timestamp=WHEN),
        )


def test_error_envelope_shape() -> None:
    body = ApiErrorResponse(
        status=400,
        code="VALIDATION_FAILED",
        message="1 field is invalid.",
        errors=[
            FieldError(
                field="amount",
                location="body",
                code="OUT_OF_RANGE",
                message="Amount must be between 10.00 and 1000.00 USD.",
                context={"min": "10.00", "max": "1000.00"},
            )
        ],
        meta=ErrorMeta(
            request_id="req_1", timestamp=WHEN, docs_url="/docs#errors-validation_failed"
        ),
    ).model_dump(mode="json")

    assert list(body) == ENVELOPE_KEYS
    assert body["error"] is True
    assert body["data"] is None
    assert body["errors"][0] == {
        "field": "amount",
        "location": "body",
        "code": "OUT_OF_RANGE",
        "message": "Amount must be between 10.00 and 1000.00 USD.",
        "context": {"min": "10.00", "max": "1000.00"},
    }
    assert body["meta"]["docsUrl"] == "/docs#errors-validation_failed"


def test_field_error_context_defaults_to_empty_object() -> None:
    error = FieldError(field="x", location="query", code="REQUIRED", message="x is required.")
    assert error.model_dump(mode="json")["context"] == {}


def test_field_error_rejects_unknown_location() -> None:
    with pytest.raises(ValidationError):
        FieldError(field="x", location="cookie", code="REQUIRED", message="m")  # type: ignore[arg-type]


def test_success_meta_has_no_docs_url() -> None:
    assert list(Meta(request_id="r", timestamp=WHEN).model_dump(mode="json")) == [
        "requestId",
        "timestamp",
    ]


def test_camel_model_accepts_either_name_on_input() -> None:
    assert Item(itemId="a", createdAt=WHEN).item_id == "a"  # type: ignore[call-arg]
    assert Item(item_id="a", created_at=WHEN).item_id == "a"


def test_time_is_converted_to_utc_with_z() -> None:
    harare = timezone(timedelta(hours=2))
    assert to_utc_z(datetime(2026, 12, 9, 12, 15, 30, 999, tzinfo=harare)) == "2026-12-09T10:15:30Z"


def test_naive_time_is_refused() -> None:
    with pytest.raises(ValueError, match="naive"):
        to_utc_z(datetime(2026, 12, 9, 10, 15))  # noqa: DTZ001


def test_loosely_typed_data_still_serializes_with_camel_keys() -> None:
    body = ApiResponse[object](
        status=200,
        code=SuccessCode.OK,
        message="m",
        data=Item(item_id="a", created_at=WHEN),
        meta=Meta(request_id="r", timestamp=WHEN),
    ).model_dump(mode="json")
    assert body["data"] == {"itemId": "a", "createdAt": "2026-12-09T10:15:00Z"}
