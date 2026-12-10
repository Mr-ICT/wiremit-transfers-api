"""@retry_on_conflict: retry a whole use case on a Postgres serialization failure or deadlock."""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from functools import wraps

from sqlalchemy.exc import DBAPIError

from app.shared.db.transaction import in_transaction
from app.shared.kernel.errors import ServiceUnavailable

RETRYABLE_SQLSTATES = frozenset({"40001", "40P01"})  # serialization_failure, deadlock_detected
BASE_DELAY_SECONDS = 0.05

logger = logging.getLogger("app.retry")


class TransientConflict(Exception):
    """Raised by a repository when it translates a retryable database conflict."""


def _sqlstate(exc: BaseException) -> str | None:
    if not isinstance(exc, DBAPIError):
        return None
    for candidate in (exc.orig, getattr(exc.orig, "__cause__", None)):
        code = getattr(candidate, "sqlstate", None) or getattr(candidate, "pgcode", None)
        if code:
            return str(code)
    return None


def is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, TransientConflict):
        return True
    return isinstance(exc, DBAPIError) and _sqlstate(exc) in RETRYABLE_SQLSTATES


def retry_on_conflict[**P, R](
    attempts: int = 3,
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    """Outermost service decorator: each attempt runs in a fresh transaction.

    Backoff is 50 ms x 2^n plus jitter. After the last attempt raises SERVICE_UNAVAILABLE.
    Inside an outer transaction it never retries (the outer one is already aborted).
    """
    if callable(attempts):
        raise TypeError("use @retry_on_conflict() or @retry_on_conflict(attempts=n)")
    if attempts < 1:
        raise ValueError("attempts must be at least 1")

    def decorate(func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            for attempt in range(attempts):
                try:
                    return await func(*args, **kwargs)
                except Exception as exc:
                    if not is_retryable(exc) or in_transaction():
                        raise
                    fields = {
                        "operation": func.__qualname__,
                        "attempt": attempt + 1,
                        "sqlstate": _sqlstate(exc),
                    }
                    if attempt == attempts - 1:
                        logger.warning("retry_gave_up", extra={"fields": fields})
                        raise ServiceUnavailable() from exc
                    logger.info("retry", extra={"fields": fields})
                    delay = BASE_DELAY_SECONDS * 2**attempt
                    await asyncio.sleep(delay + random.uniform(0, delay))  # noqa: S311  # jitter, not crypto
            raise AssertionError("unreachable")

        return wrapper

    return decorate
