"""A fake session factory that records what @transactional does, without a database."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import TracebackType
from typing import Any


@dataclass
class FakeSession:
    statements: list[str] = field(default_factory=list)
    outcome: str | None = None  # "commit" or "rollback"
    closed: bool = False

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self.statements.append(str(statement))

    def begin(self) -> _FakeTransaction:
        return _FakeTransaction(self)

    async def __aenter__(self) -> FakeSession:
        return self

    async def __aexit__(self, *exc: object) -> None:
        self.closed = True


@dataclass
class _FakeTransaction:
    session: FakeSession

    async def __aenter__(self) -> _FakeTransaction:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.session.outcome = "rollback" if exc_type else "commit"


@dataclass
class FakeSessionFactory:
    sessions: list[FakeSession] = field(default_factory=list)

    def __call__(self) -> FakeSession:
        session = FakeSession()
        self.sessions.append(session)
        return session
