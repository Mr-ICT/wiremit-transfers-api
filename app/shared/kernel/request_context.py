"""The current request id, visible to any code running inside that request."""

import secrets
import string
from contextvars import ContextVar

_ALPHABET = string.ascii_letters + string.digits

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    return _request_id.get()


def set_request_id(request_id: str | None) -> object:
    """Set the id for the current context; returns a token for reset_request_id."""
    return _request_id.set(request_id)


def reset_request_id(token: object) -> None:
    _request_id.reset(token)  # type: ignore[arg-type]


def new_request_id() -> str:
    """A fresh id: req_ plus 8 random letters and digits."""
    return "req_" + "".join(secrets.choice(_ALPHABET) for _ in range(8))
