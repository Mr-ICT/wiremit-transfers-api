"""Exception handlers: whatever goes wrong, the client gets the error envelope.

install_error_handling(app) is the one call the composition root makes. It registers:

    AppError                      -> the code's catalog status (handle_app_error)
    RequestValidationError        -> 400 VALIDATION_FAILED with field errors (incl. MALFORMED_JSON)
    starlette HTTPException       -> routing 404 ROUTE_NOT_FOUND, 405 METHOD_NOT_ALLOWED, ...
    database unreachable          -> 503 SERVICE_UNAVAILABLE
    Exception (catch-all)         -> 500 INTERNAL_ERROR, full error logged with the requestId

and appends the error catalog to the OpenAPI description, so meta.docsUrl anchors exist at /docs.

Middleware is added by the composition root, outermost first:

    RequestIdMiddleware -> BodySizeLimitMiddleware -> AccessLogMiddleware

Starlette adds middleware outside-in in reverse call order, so:

    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(RequestIdMiddleware)

The catch-all handler runs in Starlette's ServerErrorMiddleware, outside every user middleware,
so it reads the request id from request.state (set by RequestIdMiddleware) rather than from the
context variable, and build_error() sets the X-Request-Id header itself.
"""

import logging
from collections.abc import Mapping
from types import TracebackType

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.shared.kernel.errors import AppError, ErrorCode
from app.shared.kernel.request_context import reset_request_id, set_request_id
from app.shared.web.error_catalog import catalog_markdown
from app.shared.web.responses import build_error
from app.shared.web.validation import field_errors_from, summary_message

logger = logging.getLogger("app.errors")

# Statuses Starlette itself raises (routing, auth helpers, body parsing) and the code each becomes.
_HTTP_STATUS_CODES: Mapping[int, ErrorCode] = {
    400: ErrorCode.VALIDATION_FAILED,
    401: ErrorCode.UNAUTHENTICATED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.ROUTE_NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    413: ErrorCode.PAYLOAD_TOO_LARGE,
    503: ErrorCode.SERVICE_UNAVAILABLE,
}
# Modules whose OSErrors mean "cannot reach the database" (connection refused, DNS, timeout).
_DATABASE_MODULES = ("asyncpg", "sqlalchemy")


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return build_error(
        exc.code, exc.message, field_errors=exc.field_errors, request_id=_request_id(request)
    )


async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    issues = field_errors_from(exc.errors())
    return build_error(
        ErrorCode.VALIDATION_FAILED,
        summary_message(issues),
        field_errors=issues,
        request_id=_request_id(request),
    )


async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_STATUS_CODES.get(exc.status_code)
    if code is None:
        return await handle_unexpected(request, exc)
    # Keep headers such as Allow (405) and WWW-Authenticate (401); the detail text is dropped.
    return build_error(code, headers=exc.headers, request_id=_request_id(request))


async def handle_database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, OSError) and not _raised_by_database(exc.__traceback__):
        return await handle_unexpected(request, exc)
    logger.warning(
        "database_unavailable",
        extra={"fields": {"errorType": type(exc).__name__, "path": request.url.path}},
    )
    return build_error(ErrorCode.SERVICE_UNAVAILABLE, request_id=_request_id(request))


async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all: log everything with the request id, return only INTERNAL_ERROR."""
    request_id = _request_id(request)
    token = set_request_id(request_id)  # the log formatter reads the id from the context
    try:
        logger.error(
            "unhandled_error",
            exc_info=(type(exc), exc, exc.__traceback__),
            extra={
                "fields": {
                    "errorType": type(exc).__name__,
                    "method": request.method,
                    "path": request.url.path,
                }
            },
        )
    finally:
        reset_request_id(token)
    return build_error(ErrorCode.INTERNAL_ERROR, request_id=request_id)


def _raised_by_database(tb: TracebackType | None) -> bool:
    while tb is not None:
        module = tb.tb_frame.f_globals.get("__name__", "")
        if module.split(".", 1)[0] in _DATABASE_MODULES:
            return True
        tb = tb.tb_next
    return False


def install_error_handling(app: FastAPI) -> None:
    """Register every exception handler and document the error catalog. Call once per app."""
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    # A driver that cannot connect raises OSError (refused, DNS, timeout); SQLAlchemy wraps most
    # of these, but not all. Other OSErrors still go to the catch-all.
    for database_error in (OperationalError, InterfaceError, PoolTimeoutError, OSError):
        app.add_exception_handler(database_error, handle_database_unavailable)
    app.add_exception_handler(Exception, handle_unexpected)

    catalog = catalog_markdown()
    app.description = f"{app.description}\n\n{catalog}" if app.description else catalog
    app.openapi_schema = None  # rebuild with the catalog if it was generated already
