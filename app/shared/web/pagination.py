"""Keyset pagination: an opaque cursor of the last row's (created_at, id), newest first.

The next page runs WHERE (created_at, id) < (:c, :i) ORDER BY created_at DESC, id DESC
LIMIT :limit + 1; the extra row only says whether there is more. There is no total count.

This module imports nothing from FastAPI, so services and repositories can use Cursor and
CursorPage without depending on the web framework.
"""

import base64
import binascii
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
MAX_CURSOR_LENGTH = 200  # a real cursor is about 100 characters; refuse anything far larger
# base64 decoding silently skips characters outside its alphabet, so check them first.
_CURSOR_ALPHABET = re.compile(r"^[A-Za-z0-9_-]+$")


class InvalidCursor(ValueError):
    """The cursor was not produced by this API, or was changed. Maps to 400 INVALID_CURSOR."""

    def __init__(self) -> None:
        super().__init__("The cursor is not valid. Start again from the first page.")


@dataclass(frozen=True, slots=True)
class Cursor:
    """Position after the last row of a page."""

    created_at: datetime
    id: UUID


def encode_cursor(created_at: datetime, row_id: UUID) -> str:
    """URL-safe base64 of {"c": <UTC ISO time, microseconds>, "i": <uuid>}, without padding."""
    if created_at.tzinfo is None:
        raise ValueError("created_at must be timezone-aware")
    payload = {
        "c": created_at.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z"),
        "i": str(row_id),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(token: str) -> Cursor:
    """Turn a cursor back into a position; raise InvalidCursor for anything malformed."""
    if len(token) > MAX_CURSOR_LENGTH or not _CURSOR_ALPHABET.fullmatch(token):
        raise InvalidCursor
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        payload = json.loads(raw)
    except (binascii.Error, ValueError) as exc:  # bad base64, bad UTF-8 or bad JSON
        raise InvalidCursor from exc
    if not isinstance(payload, dict) or set(payload) != {"c", "i"}:
        raise InvalidCursor
    created_at, row_id = payload["c"], payload["i"]
    if not isinstance(created_at, str) or not isinstance(row_id, str):
        raise InvalidCursor
    try:
        when = datetime.fromisoformat(created_at)
        uuid = UUID(row_id)
        if when.tzinfo is None:
            raise InvalidCursor
        # An extreme offset can push the time outside datetime's range when normalised.
        return Cursor(created_at=when.astimezone(UTC), id=uuid)
    except (ValueError, OverflowError) as exc:
        raise InvalidCursor from exc


Limit = Annotated[int, Field(ge=1, le=MAX_LIMIT)]
"""Page size: 1 to 100. A value outside that range fails request validation (400)."""


class PageQuery:
    """Class dependency for list routes: PageParams = Annotated[PageQuery, Depends()].

    Reads ?limit= and ?cursor= and decodes the cursor once, before the controller runs.
    """

    def __init__(self, limit: Limit = DEFAULT_LIMIT, cursor: str | None = None) -> None:
        self.limit = limit
        self.cursor = decode_cursor(cursor) if cursor is not None else None


@dataclass(frozen=True, slots=True)
class CursorPage[T]:
    """One page of items plus what the client needs to fetch the next one."""

    items: list[T]
    limit: int
    has_more: bool
    next_cursor: str | None

    @classmethod
    def from_rows[R](
        cls,
        rows: Sequence[R],
        limit: int,
        position: Callable[[R], tuple[datetime, UUID]],
    ) -> "CursorPage[R]":
        """Build a page from up to limit + 1 rows fetched newest first.

        position returns a row's (created_at, id); the cursor points after the last kept row.
        """
        has_more = len(rows) > limit
        items = list(rows[:limit])
        next_cursor = encode_cursor(*position(items[-1])) if has_more else None
        return CursorPage(items=items, limit=limit, has_more=has_more, next_cursor=next_cursor)

    def map[U](self, convert: Callable[[T], U]) -> "CursorPage[U]":
        """Same page with each item converted, e.g. domain entity to response DTO."""
        return CursorPage(
            items=[convert(item) for item in self.items],
            limit=self.limit,
            has_more=self.has_more,
            next_cursor=self.next_cursor,
        )
