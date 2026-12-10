"""The only ways a controller returns a success: ok(), created(), replayed(), page().

Each one builds the envelope, sets the HTTP status from the same value as the body's status,
and adds the documented headers. Messages are written by the caller, e.g.
ok(dto, message="Transfer cancelled.").
"""

from typing import Any

from fastapi.responses import JSONResponse

from app.shared.kernel.request_context import get_request_id
from app.shared.web.envelope import (
    ApiListResponse,
    ApiResponse,
    Meta,
    Pagination,
    SuccessCode,
    utc_now,
)
from app.shared.web.middleware import new_request_id
from app.shared.web.pagination import CursorPage

NO_STORE = {"Cache-Control": "no-store"}
REPLAYED_HEADER = "Idempotent-Replayed"


def _meta() -> Meta:
    # The request id middleware sets this for every request; the fallback only matters when a
    # helper is called outside a request (scripts, tests without the middleware).
    return Meta(request_id=get_request_id() or new_request_id(), timestamp=utc_now())


def _respond(
    body: ApiResponse[Any] | ApiListResponse[Any], headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        content=body.model_dump(mode="json"),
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
