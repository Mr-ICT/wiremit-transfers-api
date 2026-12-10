"""Application settings, read once from environment variables."""

from decimal import Decimal
from enum import Enum
from functools import lru_cache
from typing import Any
from urllib.parse import parse_qs, urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnv(str, Enum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"

MIN_JWT_SECRET_BYTES = 32
_POSTGRES_SCHEMES = {"postgres", "postgresql", "postgresql+asyncpg"}
_TLS_MODES = {"allow", "prefer", "require", "verify-ca", "verify-full"}
_UNSUPPORTED_TLS_PARAMS = {"sslrootcert", "sslcert", "sslkey", "sslpassword", "sslcrl"}


def asyncpg_connection(url: str) -> tuple[str, dict[str, Any]]:
    """Turn any PostgreSQL URL into an asyncpg URL plus driver connect arguments.

    - postgres:// and postgresql:// become postgresql+asyncpg://
    - every query parameter is dropped (sslmode, channel_binding, options, ... are libpq-only
      and asyncpg rejects them); sslmode is translated into asyncpg's ``ssl`` argument
    - prepared-statement caches are always off so the same URL works behind a pooler or direct
    """
    parts = urlsplit(url)
    if parts.scheme not in _POSTGRES_SCHEMES:
        raise ValueError("database URL must start with postgres:// or postgresql://")
    query = parse_qs(parts.query)
    if unsupported := sorted(_UNSUPPORTED_TLS_PARAMS & query.keys()):
        raise ValueError(f"database URL parameter not supported: {', '.join(unsupported)}")
    sslmode = query.get("sslmode", ["disable"])[-1]
    if sslmode not in _TLS_MODES | {"disable"}:
        raise ValueError("unsupported sslmode in database URL")

    connect_args: dict[str, Any] = {
        "ssl": sslmode if sslmode in _TLS_MODES else False,
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
    }
    return urlunsplit(("postgresql+asyncpg", parts.netloc, parts.path, "", "")), connect_args


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    app_env: AppEnv = AppEnv.DEVELOPMENT
    database_url: SecretStr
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

    @field_validator("database_url")
    @classmethod
    def _url_is_usable(cls, value: SecretStr) -> SecretStr:
        asyncpg_connection(value.get_secret_value())
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings; raises at start-up if any value is missing or invalid."""
    return Settings()  # type: ignore[call-arg]  # values come from the environment
