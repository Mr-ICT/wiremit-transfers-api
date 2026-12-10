"""The one response envelope every route except GET /health uses.

Keys are camelCase on the wire; Python code uses snake_case names. Models here describe the shape
for OpenAPI and for building responses; the helpers in responses.py fill them in.
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, WithJsonSchema
from pydantic.alias_generators import to_camel


def to_utc_z(value: datetime) -> str:
    """ISO 8601 in UTC with a trailing Z, to the second: 2026-12-09T10:15:00Z."""
    if value.tzinfo is None:
        raise ValueError("naive datetimes are not allowed; use an aware UTC datetime")
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


UtcDateTime = Annotated[
    datetime,
    PlainSerializer(to_utc_z, return_type=str),
    WithJsonSchema({"type": "string", "format": "date-time"}, mode="serialization"),
]
"""A datetime that always serializes as UTC with Z. Use it for every time field in a response."""


class CamelModel(BaseModel):
    """Base for response models: snake_case in Python, camelCase in JSON."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
        # Fields with defaults are always sent, so the response schema marks them required:
        # generated clients then type error, data and errors as present, never optional.
        json_schema_serialization_defaults_required=True,
    )


class SuccessCode(StrEnum):
    OK = "OK"
    CREATED = "CREATED"
    REPLAYED = "REPLAYED"


FieldLocation = Literal["body", "query", "path", "header"]


class FieldError(CamelModel):
    """One problem with one input field, so a form can highlight it."""

    field: str
    location: FieldLocation
    code: str
    message: str
    context: dict[str, Any] = Field(default_factory=dict)


class Meta(CamelModel):
    request_id: str
    timestamp: UtcDateTime


class ErrorMeta(Meta):
    docs_url: str


class Pagination(CamelModel):
    limit: int
    count: int
    has_more: bool
    next_cursor: str | None


class ApiResponse[T](CamelModel):
    """Success envelope for a single resource (or any non-list payload)."""

    error: Literal[False] = False
    status: int
    code: SuccessCode
    message: str
    data: T
    errors: list[FieldError] = Field(default_factory=list)
    meta: Meta


class ApiListResponse[T](CamelModel):
    """Success envelope for a list endpoint: data is a list and pagination is present.

    Declared on its own (not as a subclass) so the keys keep the documented order, with
    pagination right after data.
    """

    error: Literal[False] = False
    status: int
    code: SuccessCode
    message: str
    data: list[T]
    pagination: Pagination
    errors: list[FieldError] = Field(default_factory=list)
    meta: Meta


class ApiErrorResponse(CamelModel):
    """Error envelope, used here only to document error responses in OpenAPI.

    code is a plain string until the error code catalog lands; building error responses and the
    exception handlers come with it.
    """

    error: Literal[True] = True
    status: int
    code: str
    message: str
    data: None = None
    errors: list[FieldError] = Field(default_factory=list)
    meta: ErrorMeta


def utc_now() -> datetime:
    return datetime.now(UTC)
