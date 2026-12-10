"""Application settings, read once from environment variables."""

from decimal import Decimal
from functools import lru_cache
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_JWT_SECRET_BYTES = 32
_POSTGRES_SCHEMES = {"postgres", "postgresql", "postgresql+asyncpg"}


def to_asyncpg_url(url: str) -> str:
    """Turn a Postgres URL as the provider gives it into an asyncpg URL.

    The query string (sslmode, channel_binding) is dropped: those are libpq-only options that
    asyncpg rejects. TLS is configured on the engine instead.
    """
    parts = urlsplit(url)
    if parts.scheme not in _POSTGRES_SCHEMES:
        raise ValueError("database URL must start with postgres:// or postgresql://")
    return urlunsplit(("postgresql+asyncpg", parts.netloc, parts.path, "", ""))


def is_pooled_url(url: str) -> bool:
    """A pooled endpoint (PgBouncer in transaction mode) has '-pooler' in its host name."""
    return "-pooler" in (urlsplit(url).hostname or "")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    database_url: str  # pooled endpoint: API and worker
    database_url_unpooled: str | None = None  # direct endpoint: migrations, seeding, CLI
    test_database_url: str | None = None  # direct endpoint of the test branch: pytest only
    jwt_secret: SecretStr
    jwt_ttl_seconds: int = Field(default=900, gt=0)
    worker_poll_seconds: float = Field(default=2, gt=0)
    settlement_delay_seconds: int = Field(default=60, ge=0)
    demo_starting_balance: Decimal = Field(default=Decimal("2500.00"), ge=0, decimal_places=2)

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode("utf-8")) < MIN_JWT_SECRET_BYTES:
            raise ValueError(f"JWT_SECRET must be at least {MIN_JWT_SECRET_BYTES} bytes")
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings; raises at start-up if any value is missing or invalid."""
    return Settings()  # type: ignore[call-arg]  # values come from the environment
