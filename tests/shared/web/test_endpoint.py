from enum import StrEnum
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.shared.web.endpoint import ERROR_CODES_EXTENSION, endpoint
from app.shared.web.envelope import ApiListResponse, ApiResponse, CamelModel
from app.shared.web.pagination import CursorPage
from app.shared.web.responses import created, ok, page


class Code(StrEnum):  # stands in for the error code enum
    TRANSFER_NOT_FOUND = "TRANSFER_NOT_FOUND"
    TRANSFER_NOT_CANCELLABLE = "TRANSFER_NOT_CANCELLABLE"


class Thing(CamelModel):
    thing_name: str


def _router() -> APIRouter:
    router = APIRouter()

    @endpoint(
        router.patch,
        "/things/{thing_id}/cancel",
        data=Thing,
        errors=[Code.TRANSFER_NOT_FOUND, Code.TRANSFER_NOT_CANCELLABLE],
        summary="Cancel a thing",
        tags=["things"],
    )
    async def cancel_thing(thing_id: str) -> JSONResponse:
        return ok(Thing(thing_name=thing_id), message="Thing cancelled.")

    @endpoint(
        router.post,
        "/things",
        data=Thing,
        errors=["TRANSFER_NOT_FOUND"],
        summary="Create a thing",
        status_code=201,
        replayable=True,
    )
    async def create_thing() -> JSONResponse:
        return created(Thing(thing_name="new"), message="Thing created.", location="/things/1")

    @endpoint(router.get, "/things", data=Thing, errors=[], summary="List", paginated=True)
    async def list_things() -> JSONResponse:
        result = CursorPage[Thing](
            items=[Thing(thing_name="a")], limit=20, has_more=False, next_cursor=None
        )
        return page(result, message="1 thing returned.")

    @endpoint(router.post, "/logout", data=None, errors=[], summary="Log out", status_code=204)
    async def logout() -> None:
        return None

    return router


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(_router())
    return app


def _route(router: APIRouter, name: str) -> APIRoute:
    # Read the router itself: the app wraps included routers rather than copying their routes.
    return next(r for r in router.routes if isinstance(r, APIRoute) and r.name == name)


def test_sets_envelope_response_model_and_status() -> None:
    router = _router()
    cancel = _route(router, "cancel_thing")
    assert cancel.response_model == ApiResponse[Thing]
    assert cancel.status_code == 200
    assert cancel.summary == "Cancel a thing"
    assert cancel.tags == ["things"]
    assert _route(router, "create_thing").status_code == 201
    assert _route(router, "list_things").response_model == ApiListResponse[Thing]
    assert _route(router, "logout").response_model is None


def test_records_declared_and_common_error_codes_on_the_route() -> None:
    cancel = _route(_router(), "cancel_thing")
    assert cancel.openapi_extra is not None
    assert cancel.openapi_extra[ERROR_CODES_EXTENSION] == [
        "TRANSFER_NOT_FOUND",
        "TRANSFER_NOT_CANCELLABLE",
        "VALIDATION_FAILED",
        "UNAUTHENTICATED",
        "INTERNAL_ERROR",
    ]


def test_openapi_documents_success_and_error_envelopes() -> None:
    schema: dict[str, Any] = _app().openapi()
    operation = schema["paths"]["/things/{thing_id}/cancel"]["patch"]
    assert set(operation["responses"]) == {"200", "400", "401", "500", "4XX", "default"}
    assert "TRANSFER_NOT_CANCELLABLE" in operation["responses"]["4XX"]["description"]
    error_ref = operation["responses"]["400"]["content"]["application/json"]["schema"]["$ref"]
    assert error_ref.endswith("/ApiErrorResponse")
    assert operation[ERROR_CODES_EXTENSION][0] == "TRANSFER_NOT_FOUND"

    error_schema = schema["components"]["schemas"]["ApiErrorResponse"]
    assert list(error_schema["properties"]) == [
        "error",
        "status",
        "code",
        "message",
        "data",
        "errors",
        "meta",
    ]


def test_replayable_create_documents_201_and_200() -> None:
    operation = _app().openapi()["paths"]["/things"]["post"]
    assert {"200", "201"} <= set(operation["responses"])
    assert "REPLAYED" in operation["responses"]["200"]["description"]


def test_no_4xx_entry_when_only_common_errors() -> None:
    operation = _app().openapi()["paths"]["/things"]["get"]
    assert set(operation["responses"]) == {"200", "400", "401", "500", "default"}
    assert operation[ERROR_CODES_EXTENSION] == [
        "VALIDATION_FAILED",
        "UNAUTHENTICATED",
        "INTERNAL_ERROR",
    ]


def test_decorated_routes_respond() -> None:
    client = TestClient(_app())
    assert client.patch("/things/x/cancel").json()["data"] == {"thingName": "x"}
    assert client.post("/things").status_code == 201
    assert client.get("/things").json()["pagination"]["count"] == 1
    assert client.post("/logout").status_code == 204


def test_decorator_returns_the_function_unchanged() -> None:
    router = APIRouter()

    async def handler() -> JSONResponse:
        return ok(None, message="Done.")

    assert endpoint(router.get, "/x", data=Thing, errors=[], summary="x")(handler) is handler


def test_data_is_required_except_for_204() -> None:
    router = APIRouter()
    with pytest.raises(ValueError, match="data is required"):
        endpoint(router.get, "/x", data=None, errors=[], summary="x")
    with pytest.raises(ValueError, match="no body"):
        endpoint(router.post, "/x", data=Thing, errors=[], summary="x", status_code=204)


def test_fastapi_422_is_never_documented() -> None:
    # Validation errors reach clients as 400 VALIDATION_FAILED, so 422 must not appear in /docs.
    schema: dict[str, Any] = _app().openapi()
    for operations in schema["paths"].values():
        for operation in operations.values():
            assert "422" not in operation["responses"]
            default = operation["responses"]["default"]["content"]["application/json"]["schema"]
            assert default["$ref"].endswith("/ApiErrorResponse")
    assert "HTTPValidationError" not in schema["components"]["schemas"]


def _schemas() -> dict[str, Any]:
    return _app().openapi()["components"]["schemas"]


def test_openapi_marks_every_envelope_key_required() -> None:
    schemas = _schemas()
    single = next(v for k, v in schemas.items() if k.startswith("ApiResponse"))
    listing = next(v for k, v in schemas.items() if k.startswith("ApiListResponse"))
    expected = {"error", "status", "code", "message", "data", "errors", "meta"}
    assert set(single["required"]) == expected
    assert set(listing["required"]) == expected | {"pagination"}
    assert set(schemas["ApiErrorResponse"]["required"]) == expected
    assert "context" in schemas["FieldError"]["required"]


def test_openapi_documents_timestamps_as_date_time() -> None:
    timestamp = _schemas()["Meta"]["properties"]["timestamp"]
    assert timestamp["type"] == "string"
    assert timestamp["format"] == "date-time"


@pytest.mark.parametrize(("status_code", "paginated"), [(200, False), (201, True)])
def test_replayable_only_on_a_create_route(status_code: int, paginated: bool) -> None:
    router = APIRouter()
    with pytest.raises(ValueError, match="replayable"):
        endpoint(
            router.post,
            "/x",
            data=Thing,
            errors=[],
            summary="x",
            status_code=status_code,
            paginated=paginated,
            replayable=True,
        )
