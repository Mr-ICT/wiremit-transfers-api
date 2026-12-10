"""@use_case: one structured log line per service call."""

import logging
import time
from collections.abc import Awaitable, Callable
from functools import wraps

from app.shared.kernel.errors import AppError

logger = logging.getLogger("app.use_case")


def use_case[**P, R](
    name: str,
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    """Log the use case name, outcome, error code and duration. Never logs arguments (no PII).

    The request id is added to every line by the JSON log formatter.
    """

    def decorate(func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            start = time.perf_counter()
            fields: dict[str, object] = {"useCase": name}
            try:
                result = await func(*args, **kwargs)
            except AppError as exc:
                fields |= {"outcome": "error", "errorCode": str(exc.code)}
                raise
            except Exception as exc:
                fields |= {"outcome": "crash", "errorType": type(exc).__name__}
                raise
            except BaseException:  # task cancelled or interpreter exiting
                fields["outcome"] = "cancelled"
                raise
            else:
                fields["outcome"] = "ok"
                return result
            finally:
                fields["durationMs"] = round((time.perf_counter() - start) * 1000, 2)
                logger.info("use_case", extra={"fields": fields})

        return wrapper

    return decorate
