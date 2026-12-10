from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt

ALGORITHM = "HS256"
ISSUER = "wiremit-transfers"
AUDIENCE = "wiremit-api"
LEEWAY_SECONDS = 30


def create_access_token(
    customer_id: UUID, *, secret: str, ttl_seconds: int
) -> tuple[str, UUID]:
    """Return (encoded_token, jti)."""
    jti = uuid4()
    now = datetime.now(UTC)
    payload = {
        "sub": str(customer_id),
        "jti": str(jti),
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
        "iss": ISSUER,
        "aud": AUDIENCE,
    }
    token = jwt.encode(payload, secret, algorithm=ALGORITHM)
    return token, jti


def decode_access_token(token: str, *, secret: str) -> dict:
    """Decode and verify. Raises jwt.exceptions on any failure."""
    return jwt.decode(
        token,
        secret,
        algorithms=[ALGORITHM],
        issuer=ISSUER,
        audience=AUDIENCE,
        leeway=timedelta(seconds=LEEWAY_SECONDS),
        options={"require": ["sub", "jti", "iat", "exp", "iss", "aud"]},
    )
