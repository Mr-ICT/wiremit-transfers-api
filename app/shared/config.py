"""Application settings, read once from environment variables."""

from decimal import Decimal
from functools import lru_cache
from typing import Any
from urllib.parse import parse_qs, urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_JWT_SECRET_BYTES = 32
_POSTGRES_SCHEMES = {"postgres", "postgresql", "postgresql+asyncpg"}
_TLS_MODES = {"allow", "prefer", "require", "verify-ca", "verify-full"}
# TLS file options asyncpg would need but that we do not pass through; refuse rather than drop.
_UNSUPPORTED_TLS_PARAMS = {"sslrootcert", "sslcert", "sslkey", "sslpassword", "sslcrl"}


def asyncpg_connection(url: str, *, pooler: bool = False) -> tuple[str, dict[str, Any]]:
    """Turn any PostgreSQL URL into an asyncpg URL plus driver connect arguments.

    - postgres:// and postgresql:// become postgresql+asyncpg://
    - every query parameter is dropped (sslmode, channel_binding, options, ... are libpq-only
      and asyncpg rejects them); sslmode is translated into asyncpg's ``ssl`` argument
    - behind a transaction-mode pooler (pooler=True) prepared-statement caches are turned off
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

    connect_args: dict[str, Any] = {"ssl": sslmode if sslmode in _TLS_MODES else False}
    if pooler:
        connect_args |= {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
    return urlunsplit(("postgresql+asyncpg", parts.netloc, parts.path, "", "")), connect_args


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    # URLs hold passwords, so they are secrets: hidden in repr and logs.
    database_url: SecretStr  # API and worker at runtime
    database_url_unpooled: SecretStr = SecretStr(
        ""
    )  # migrations, seeding, CLI; default database_url
    database_pooler: bool = False  # true when database_url goes through a transaction pooler
    test_database_url: SecretStr | None = None  # pytest only; never the runtime database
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

    @field_validator("database_url", "database_url_unpooled", "test_database_url")
    @classmethod
    def _url_is_usable(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and value.get_secret_value():
            asyncpg_connection(value.get_secret_value())  # raises ValueError at start-up
        return value

    @model_validator(mode="before")
    @classmethod
    def _unpooled_defaults_to_database_url(cls, data: Any) -> Any:
        has_url = isinstance(data, dict) and data.get("database_url")
        if has_url and not data.get("database_url_unpooled"):
            return data | {"database_url_unpooled": data["database_url"]}
        return data


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings; raises at start-up if any value is missing or invalid."""
    return Settings()  # type: ignore[call-arg]  # values come from the environment
