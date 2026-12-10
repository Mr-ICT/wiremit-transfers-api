"""The only ways a controller returns a success: ok(), created(), replayed(), page().

Each one builds the envelope, sets the HTTP status from the same value as the body's status,
and adds the documented headers. Messages are written by the caller, e.g.
ok(dto, message="Transfer cancelled.").

build_error() is the one way any error response is built, by exception handlers and middleware
alike. Controllers never call it: they raise AppError subclasses.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi.responses import JSONResponse

from app.shared.kernel.errors import DEFAULT_MESSAGES, ErrorCode, FieldIssue
from app.shared.kernel.request_context import get_request_id, new_request_id
from app.shared.web.envelope import (
    ApiErrorResponse,
    ApiListResponse,
    ApiResponse,
    ErrorMeta,
    FieldError,
    Meta,
    Pagination,
    SuccessCode,
    utc_now,
)
from app.shared.web.error_catalog import docs_url, status_for
from app.shared.web.pagination import CursorPage

NO_STORE = {"Cache-Control": "no-store"}
REPLAYED_HEADER = "Idempotent-Replayed"
REQUEST_ID_HEADER = "X-Request-Id"


def _meta() -> Meta:
    # The request id middleware sets this for every request; the fallback only matters when a
    # helper is called outside a request (scripts, tests without the middleware).
    return Meta(request_id=get_request_id() or new_request_id(), timestamp=utc_now())


def _respond(
    body: ApiResponse[Any] | ApiListResponse[Any], headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        content=body.model_dump(mode="json", by_alias=True),
        status_code=body.status,
        headers={**NO_STORE, **(headers or {})},
    )


def _single(status: int, code: SuccessCode, data: Any, message: str) -> ApiResponse[Any]:
    return ApiResponse[Any](status=status, code=code, message=message, data=data, meta=_meta())


def ok(data: Any, *, message: str) -> JSONResponse:
    """200 OK with one resource (or any non-list payload)."""
    return _respond(_single(200, SuccessCode.OK, data, message))


def created(data: Any, *, message: str, location: str) -> JSONResponse:
    """201 Created. location is the new resource's path and is sent as the Location header."""
    return _respond(_single(201, SuccessCode.CREATED, data, message), {"Location": location})


def replayed(data: Any, *, message: str) -> JSONResponse:
    """200 REPLAYED: an idempotent retry; data is the original resource, nothing new was made."""
    return _respond(_single(200, SuccessCode.REPLAYED, data, message), {REPLAYED_HEADER: "true"})


def page(result: CursorPage[Any], *, message: str) -> JSONResponse:
    """200 OK with a list and its pagination block."""
    body = ApiListResponse[Any](
        status=200,
        code=SuccessCode.OK,
        message=message,
        data=result.items,
        pagination=Pagination(
            limit=result.limit,
            count=len(result.items),
            has_more=result.has_more,
            next_cursor=result.next_cursor,
        ),
        meta=_meta(),
    )
    return _respond(body)


def build_error(
    code: ErrorCode,
    message: str | None = None,
    *,
    field_errors: Sequence[FieldIssue] = (),
    headers: Mapping[str, str] | None = None,
    request_id: str | None = None,
) -> JSONResponse:
    """The error envelope for code, with the catalog status and the code's default message.

    request_id defaults to the current request's id. The X-Request-Id header is set here too,
    because the catch-all handler answers outside the request id middleware.
    """
    request_id = request_id or get_request_id() or new_request_id()
    status = status_for(code)
    body = ApiErrorResponse(
        status=status,
        code=code,
        message=message or DEFAULT_MESSAGES[code],
        errors=[
            FieldError(
                field=issue.field,
                location=issue.location,
                code=issue.code,
                message=issue.message,
                context=dict(issue.context),
            )
            for issue in field_errors
        ],
        meta=ErrorMeta(request_id=request_id, timestamp=utc_now(), docs_url=docs_url(code)),
    )
    return JSONResponse(
        content=body.model_dump(mode="json", by_alias=True),
        status_code=status,
        headers={**(headers or {}), **NO_STORE, REQUEST_ID_HEADER: request_id},
    )
