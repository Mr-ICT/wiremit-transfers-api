"""@endpoint: the one way routes are declared, so every route is documented the same way.

    @endpoint(router.patch, "/transfers/{transfer_id}/cancel",
              data=TransferResponse,
              errors=["TRANSFER_NOT_FOUND", "TRANSFER_NOT_CANCELLABLE"],
              summary="Cancel a PENDING transfer")
    async def cancel_transfer(...): return ok(...)

It sets the envelope response model and status code, and documents the route's error codes plus
the ones any route can return (400, 401, 500). errors is required, so a route cannot skip it.

Every operation also gets a "default" error response. It says that any other status (413, 503, ...)
uses the same error envelope, and it stops FastAPI from documenting its own 422 body, which clients
never see: validation errors are answered with 400 VALIDATION_FAILED.

Route-specific codes are listed together under "4XX" for now; once the code to status catalog
exists they can be grouped under their own status.
"""

from collections.abc import Callable, Sequence
from typing import Any

from app.shared.web.envelope import ApiErrorResponse, ApiListResponse, ApiResponse

# Codes any route can return, documented on every route.
VALIDATION_FAILED = "VALIDATION_FAILED"
UNAUTHENTICATED = "UNAUTHENTICATED"
INTERNAL_ERROR = "INTERNAL_ERROR"
COMMON_ERRORS: dict[int, str] = {
    400: VALIDATION_FAILED,
    401: UNAUTHENTICATED,
    500: INTERNAL_ERROR,
}
ERROR_CODES_EXTENSION = "x-error-codes"

RouteMethod = Callable[..., Callable[[Callable[..., Any]], Callable[..., Any]]]


def _error_responses(declared: list[str]) -> dict[int | str, dict[str, Any]]:
    responses: dict[int | str, dict[str, Any]] = {
        status: {"model": ApiErrorResponse, "description": f"Error envelope: `{code}`."}
        for status, code in COMMON_ERRORS.items()
    }
    route_specific = [code for code in declared if code not in COMMON_ERRORS.values()]
    if route_specific:
        listed = ", ".join(f"`{code}`" for code in route_specific)
        responses["4XX"] = {
            "model": ApiErrorResponse,
            "description": f"Error envelope with one of: {listed}.",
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
    errors: Sequence[str],
    summary: str,
    status_code: int = 200,
    paginated: bool = False,
    replayable: bool = False,
    **route_kwargs: Any,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Register a route with its envelope model and its error codes.

    method: router.get, router.post, ... (bound method of an APIRouter or FastAPI app).
    data: the payload type (a list item type when paginated); None for a 204 with no body.
    errors: the codes this route raises; the common 400/401/500 codes are added automatically.
    replayable: the route may answer 200 REPLAYED instead of 201 (idempotent create).
    route_kwargs: passed through to FastAPI (tags, dependencies, description, ...).
    """
    if replayable and (status_code != 201 or paginated):
        raise ValueError("replayable is only for a create route (status_code=201, not paginated)")
    declared = list(dict.fromkeys(str(code) for code in errors))
    all_codes = list(dict.fromkeys([*declared, *COMMON_ERRORS.values()]))

    if status_code == 204:
        if data is not None:
            raise ValueError("a 204 route has no body; pass data=None")
        response_model: Any = None
    elif data is None:
        raise ValueError("data is required unless status_code is 204")
    else:
        response_model = ApiListResponse[data] if paginated else ApiResponse[data]

    responses = _error_responses(declared)
    if replayable:
        responses[200] = {
            "model": response_model,
            "description": "Idempotent replay: `REPLAYED`, header `Idempotent-Replayed: true`.",
        }

    responses.update(route_kwargs.pop("responses", {}))
    openapi_extra = {**route_kwargs.pop("openapi_extra", {}), ERROR_CODES_EXTENSION: all_codes}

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
