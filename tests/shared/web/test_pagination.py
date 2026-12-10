import base64
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID, uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.shared.kernel.errors import AppError, ErrorCode
from app.shared.web.exception_handlers import install_error_handling
from app.shared.web.pagination import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    Cursor,
    CursorPage,
    InvalidCursor,
    PageQuery,
    decode_cursor,
    encode_cursor,
)

WHEN = datetime(2026, 12, 8, 16, 2, 11, 123456, tzinfo=UTC)
ROW_ID = UUID("3a9b7c1d-0000-4000-8000-000000000001")


def _b64(payload: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")


def test_cursor_round_trips_with_microseconds() -> None:
    assert decode_cursor(encode_cursor(WHEN, ROW_ID)) == Cursor(created_at=WHEN, id=ROW_ID)


def test_cursor_is_url_safe_and_unpadded() -> None:
    for _ in range(50):
        token = encode_cursor(WHEN, uuid4())
        assert set(token) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def test_cursor_normalises_other_offsets_to_utc() -> None:
    harare = WHEN.astimezone(timezone(timedelta(hours=2)))
    decoded = decode_cursor(encode_cursor(harare, ROW_ID))
    assert decoded.created_at == WHEN
    assert decoded.created_at.tzinfo == UTC


def test_encode_refuses_naive_time() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        encode_cursor(WHEN.replace(tzinfo=None), ROW_ID)


@pytest.mark.parametrize(
    "token",
    [
        "",
        "not base64 !!",
        "x" * 201,
        _b64("just a string"),
        _b64([1, 2]),
        _b64({"c": "2026-12-08T16:02:11Z"}),
        _b64({"c": "2026-12-08T16:02:11Z", "i": str(ROW_ID), "extra": 1}),
        _b64({"c": "yesterday", "i": str(ROW_ID)}),
        _b64({"c": "2026-12-08T16:02:11", "i": str(ROW_ID)}),  # no offset
        _b64({"c": "2026-12-08T16:02:11Z", "i": "3a9b"}),
        _b64({"c": 1, "i": str(ROW_ID)}),
        base64.urlsafe_b64encode(b"\xff\xfe").decode(),
        # extreme offsets overflow datetime when normalised to UTC
        _b64({"c": "0001-01-01T00:00:00+01:00", "i": str(ROW_ID)}),
        _b64({"c": "9999-12-31T23:59:59-01:00", "i": str(ROW_ID)}),
    ],
)
def test_malformed_or_tampered_cursor_is_rejected(token: str) -> None:
    with pytest.raises(InvalidCursor):
        decode_cursor(token)


def test_flipped_character_is_rejected() -> None:
    token = encode_cursor(WHEN, ROW_ID)
    tampered = ("A" if token[0] != "A" else "B") + token[1:]
    with pytest.raises(InvalidCursor):
        decode_cursor(tampered)


@pytest.mark.parametrize("junk", ["!", "*", "+", "/", "=", " ", "\n"])
def test_characters_outside_url_safe_base64_are_rejected(junk: str) -> None:
    token = encode_cursor(WHEN, ROW_ID)
    with pytest.raises(InvalidCursor):
        decode_cursor(token[:10] + junk + token[10:])


def test_invalid_cursor_is_an_app_error_with_a_safe_message() -> None:
    error = InvalidCursor()
    assert isinstance(error, AppError)
    assert error.code is ErrorCode.INVALID_CURSOR
    assert error.message == "The cursor is not valid. Start again from the first page."


@dataclass
class Row:
    created_at: datetime
    id: UUID


def _rows(n: int) -> list[Row]:
    return [Row(WHEN - timedelta(minutes=i), uuid4()) for i in range(n)]


def _position(row: Row) -> tuple[datetime, UUID]:
    return row.created_at, row.id


def test_page_with_extra_row_has_more_and_points_after_last_kept_row() -> None:
    rows = _rows(3)
    page = CursorPage.from_rows(rows, limit=2, position=_position)
    assert page.items == rows[:2]
    assert page.has_more is True
    assert page.next_cursor is not None
    assert decode_cursor(page.next_cursor) == Cursor(rows[1].created_at, rows[1].id)


@pytest.mark.parametrize("n", [0, 1, 2])
def test_last_page_has_no_cursor(n: int) -> None:
    page = CursorPage.from_rows(_rows(n), limit=2, position=_position)
    assert len(page.items) == n
    assert page.has_more is False
    assert page.next_cursor is None


def test_map_converts_items_and_keeps_position() -> None:
    page = CursorPage.from_rows(_rows(3), limit=2, position=_position)
    mapped = page.map(lambda row: str(row.id))
    assert mapped.items == [str(row.id) for row in page.items]
    assert (mapped.limit, mapped.has_more, mapped.next_cursor) == (2, True, page.next_cursor)


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()

    @app.get("/things")
    async def things(params: Annotated[PageQuery, Depends()]) -> dict[str, object]:
        cursor = params.cursor
        return {"limit": params.limit, "cursorId": str(cursor.id) if cursor else None}

    install_error_handling(app)
    return TestClient(app, raise_server_exceptions=False)


def test_limit_defaults_to_20(client: TestClient) -> None:
    assert DEFAULT_LIMIT == 20
    assert client.get("/things").json() == {"limit": 20, "cursorId": None}


@pytest.mark.parametrize("limit", [1, MAX_LIMIT])
def test_limit_bounds_are_accepted(client: TestClient, limit: int) -> None:
    assert client.get("/things", params={"limit": limit}).json()["limit"] == limit


@pytest.mark.parametrize("limit", ["0", "-1", "101", "abc"])
def test_limit_out_of_range_fails_request_validation(client: TestClient, limit: str) -> None:
    response = client.get("/things", params={"limit": limit})
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_FAILED"


def test_bad_cursor_is_answered_as_invalid_cursor(client: TestClient) -> None:
    response = client.get("/things", params={"cursor": "garbage"})
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_CURSOR"


def test_page_query_decodes_the_cursor_once(client: TestClient) -> None:
    token = encode_cursor(WHEN, ROW_ID)
    assert client.get("/things", params={"cursor": token}).json()["cursorId"] == str(ROW_ID)


def test_page_query_raises_invalid_cursor() -> None:
    with pytest.raises(InvalidCursor):
        PageQuery(cursor="garbage")
