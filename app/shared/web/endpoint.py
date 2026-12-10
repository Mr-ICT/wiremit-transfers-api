"""@endpoint: the one way routes are declared, so every route is documented the same way.

    @endpoint(router.patch, "/transfers/{transfer_id}/cancel",
              data=TransferResponse,
              errors=[ErrorCode.TRANSFER_NOT_FOUND, ErrorCode.TRANSFER_NOT_CANCELLABLE],
              summary="Cancel a PENDING transfer")
    async def cancel_transfer(...): return ok(...)

It sets the envelope response model and status code, and documents the route's error codes plus
the ones any route can return (400 VALIDATION_FAILED, 401 UNAUTHENTICATED, 500 INTERNAL_ERROR).
errors is required, so a route cannot skip it. A public route (register, login) passes
public=True and is not documented with UNAUTHENTICATED.

Codes are grouped under their real HTTP status from the error catalog, so /docs shows, e.g.,
409 with TRANSFER_NOT_CANCELLABLE. Every operation also gets a "default" error response: any
other status (413, 503, ...) uses the same error envelope, and FastAPI's own 422 body, which
clients never see, is not documented.
"""

from collections.abc import Callable, Sequence
from typing import Any

from app.shared.kernel.errors import ErrorCode
from app.shared.web.envelope import ApiErrorResponse, ApiListResponse, ApiResponse
from app.shared.web.error_catalog import status_for

# Codes any route can return, documented on every route (UNAUTHENTICATED only if not public).
COMMON_ERRORS: tuple[ErrorCode, ...] = (
    ErrorCode.VALIDATION_FAILED,
    ErrorCode.UNAUTHENTICATED,
    ErrorCode.INTERNAL_ERROR,
)
ERROR_CODES_EXTENSION = "x-error-codes"

RouteMethod = Callable[..., Callable[[Callable[..., Any]], Callable[..., Any]]]


def _route_codes(errors: Sequence[ErrorCode], *, public: bool) -> list[ErrorCode]:
    declared = [ErrorCode(code) for code in errors]  # an unknown code fails at import time
    common = [code for code in COMMON_ERRORS if not (public and code is ErrorCode.UNAUTHENTICATED)]
    return list(dict.fromkeys([*declared, *common]))


def _error_responses(codes: Sequence[ErrorCode]) -> dict[int | str, dict[str, Any]]:
    by_status: dict[int, list[ErrorCode]] = {}
    for code in codes:
        by_status.setdefault(status_for(code), []).append(code)
    responses: dict[int | str, dict[str, Any]] = {
        status: {
            "model": ApiErrorResponse,
            "description": "Error envelope: " + ", ".join(f"`{code}`" for code in grouped) + ".",
        }
        for status, grouped in sorted(by_status.items())
    }
    responses["default"] = {
        "model": ApiErrorResponse,
        "description": "Any other error, in the same error envelope.",
    }
    return responses


def endpoint(
    method: RouteMethod,
    path: str,
    *,
    data: Any,
    errors: Sequence[ErrorCode],
    summary: str,
    public: bool = False,
    status_code: int = 200,
    paginated: bool = False,
    replayable: bool = False,
    **route_kwargs: Any,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Register a route with its envelope model and its error codes.

    method: router.get, router.post, ... (bound method of an APIRouter or FastAPI app).
    data: the payload type (a list item type when paginated); None for a 204 with no body.
    errors: the codes this route raises; the common 400/401/500 codes are added automatically.
    public: the route needs no token, so UNAUTHENTICATED is not documented for it.
    replayable: the route may answer 200 REPLAYED instead of 201 (idempotent create).
    route_kwargs: passed through to FastAPI (tags, dependencies, description, ...).
    """
    if replayable and (status_code != 201 or paginated):
        raise ValueError("replayable is only for a create route (status_code=201, not paginated)")
    codes = _route_codes(errors, public=public)

    if status_code == 204:
        if data is not None:
            raise ValueError("a 204 route has no body; pass data=None")
        response_model: Any = None
    elif data is None:
        raise ValueError("data is required unless status_code is 204")
    else:
        response_model = ApiListResponse[data] if paginated else ApiResponse[data]

    responses = _error_responses(codes)
    if replayable:
        responses[200] = {
            "model": response_model,
            "description": "Idempotent replay: `REPLAYED`, header `Idempotent-Replayed: true`.",
        }

    responses.update(route_kwargs.pop("responses", {}))
    openapi_extra = {
        **route_kwargs.pop("openapi_extra", {}),
        ERROR_CODES_EXTENSION: [str(code) for code in codes],
    }

    def register(func: Callable[..., Any]) -> Callable[..., Any]:
        method(
            path,
            response_model=response_model,
            status_code=status_code,
            summary=summary,
            responses=responses,
            openapi_extra=openapi_extra,
            **route_kwargs,
        )(func)
        return func

    return register
