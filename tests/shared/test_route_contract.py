"""R6, R11: every route is declared with @endpoint; /health is the only route outside the envelope.

Walks the real app's routes, including routers included later. FastAPI wraps an included router
in a route of its own; iter_route_contexts() unwraps it into the original APIRoute plus its
effective (prefixed) path, the same walk FastAPI uses to build the OpenAPI schema.
"""

from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, FastAPI, Response
from fastapi.routing import APIRoute, iter_route_contexts

from app.main import create_app
from app.shared.kernel.errors import ErrorCode
from app.shared.web.endpoint import ERROR_CODES_EXTENSION, endpoint
from app.shared.web.envelope import ApiListResponse, ApiResponse
from app.shared.web.responses import ok

OUTSIDE_ENVELOPE = frozenset({"/health"})  # R11
DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})


def walk_routes(app: FastAPI) -> Iterator[tuple[str, Any]]:
    """(effective path, original route) for every route, with included routers unwrapped."""
    for context in iter_route_contexts(app.routes):
        yield context.path or "", context.original_route


def declared_with_endpoint(route: Any) -> bool:
    """What @endpoint leaves behind: the error-codes extension and an envelope model (or 204)."""
    if not isinstance(route, APIRoute):
        return False
    if ERROR_CODES_EXTENSION not in (route.openapi_extra or {}):
        return False
    if route.status_code == 204:
        return route.response_model is None
    model = route.response_model
    return isinstance(model, type) and issubclass(model, ApiResponse | ApiListResponse)


def violations(app: FastAPI) -> list[str]:
    bad = []
    for path, route in walk_routes(app):
        if path in DOCS_PATHS or path in OUTSIDE_ENVELOPE:
            continue
        if not declared_with_endpoint(route):
            methods = ",".join(sorted(getattr(route, "methods", None) or []))
            bad.append(f"{methods} {path}")
    return bad


def test_every_route_of_the_app_is_declared_with_endpoint() -> None:
    app = create_app()
    paths = {path for path, _ in walk_routes(app)}
    assert "/health" in paths  # the walk sees the app's routers
    assert violations(app) == []


def test_the_walk_catches_routes_in_included_routers() -> None:
    app = create_app()
    router = APIRouter()

    @endpoint(router.get, "/things/{thing_id}", data=dict, errors=[], summary="Get a thing")
    async def good(thing_id: str) -> Response:
        return ok({"id": thing_id}, message="Thing found.")

    @endpoint(
        router.delete, "/things/{thing_id}", data=None, errors=[], summary="Delete", status_code=204
    )
    async def deleted(thing_id: str) -> None:
        return None

    @router.get("/plain")
    async def plain() -> dict[str, str]:
        return {"no": "envelope"}

    inner = APIRouter()

    @inner.post("/nested")
    async def nested() -> dict[str, str]:
        return {"no": "envelope"}

    router.include_router(inner, prefix="/inner")
    app.include_router(router, prefix="/v")

    assert sorted(violations(app)) == ["GET /v/plain", "POST /v/inner/nested"]


def test_a_route_with_a_non_envelope_model_is_caught() -> None:
    app = FastAPI()

    @app.get("/raw", response_model=dict, openapi_extra={ERROR_CODES_EXTENSION: []})
    async def raw() -> dict[str, str]:
        return {}

    assert violations(app) == ["GET /raw"]


def test_endpoint_codes_are_from_the_catalog() -> None:
    app = create_app()
    for _, route in walk_routes(app):
        if isinstance(route, APIRoute) and route.openapi_extra:
            for code in route.openapi_extra.get(ERROR_CODES_EXTENSION, []):
                assert code in set(ErrorCode)
