"""Bearer token dependency: extracts and verifies the JWT, checks revocation.

Usage in a controller:
    async def my_route(caller: CurrentCustomer): ...
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.shared.config import get_settings
from app.shared.db.transaction import current_session, transactional
from app.shared.kernel.errors import Unauthenticated

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthenticatedCustomer:
    id: UUID
    jti: UUID
    expires_at: datetime


async def _extract_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthenticatedCustomer:
    if credentials is None:
        raise Unauthenticated()

    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer="wiremit-transfers",
            audience="wiremit-api",
            leeway=30,
            options={"require": ["sub", "jti", "iat", "exp", "iss", "aud"]},
        )
    except jwt.InvalidTokenError:
        raise Unauthenticated()

    try:
        customer_id = UUID(payload["sub"])
        jti = UUID(payload["jti"])
        expires_at = datetime.fromtimestamp(payload["exp"], tz=UTC)
    except (ValueError, KeyError):
        raise Unauthenticated()

    return AuthenticatedCustomer(id=customer_id, jti=jti, expires_at=expires_at)


@transactional(read_only=True)
async def _check_revocation(
    caller: AuthenticatedCustomer = Depends(_extract_token),
) -> AuthenticatedCustomer:
    from sqlalchemy import text

    session = current_session()
    result = await session.execute(
        text("SELECT 1 FROM revoked_tokens WHERE jti = :jti"),
        {"jti": caller.jti},
    )
    if result.first() is not None:
        raise Unauthenticated()
    return caller


CurrentCustomer = Annotated[AuthenticatedCustomer, Depends(_check_revocation)]
