"""@transactional and current_session(): one service call is one database transaction."""

from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from functools import wraps
from typing import overload

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.engine import get_session_factory

_session: ContextVar[AsyncSession | None] = ContextVar("db_session", default=None)


def current_session() -> AsyncSession:
    """The session of the transaction in progress. Repositories call this; they never open one."""
    session = _session.get()
    if session is None:
        raise RuntimeError("Repository used outside a @transactional service call")
    return session


def in_transaction() -> bool:
    return _session.get() is not None


type _Async[**P, R] = Callable[P, Awaitable[R]]


@overload
def transactional[**P, R](_func: _Async[P, R], /) -> _Async[P, R]: ...
@overload
def transactional[**P, R](
    _func: None = None, /, *, read_only: bool = False
) -> Callable[[_Async[P, R]], _Async[P, R]]: ...


def transactional(_func=None, /, *, read_only=False):  # type: ignore[no-untyped-def]
    """Run the method in one transaction: COMMIT on return, ROLLBACK on any exception.

    A decorated method called from another joins the outer transaction. With read_only=True
    Postgres refuses any write in the transaction; read_only applies only to the outermost call.
    One transaction has one session: never run repository calls concurrently inside it
    (no asyncio.gather over repositories).
    """

    def decorate(func):  # type: ignore[no-untyped-def]
        @wraps(func)
        async def wrapper(*args, **kwargs):  # type: ignore[no-untyped-def]
            if _session.get() is not None:
                return await func(*args, **kwargs)
            async with get_session_factory()() as session, session.begin():
                if read_only:
                    await session.execute(text("SET TRANSACTION READ ONLY"))
                token = _session.set(session)
                try:
                    return await func(*args, **kwargs)
                finally:
                    _session.reset(token)

        return wrapper

    return decorate(_func) if _func is not None else decorate
