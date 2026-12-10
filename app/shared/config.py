"""Application settings, read once from environment variables."""

from decimal import Decimal
from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_JWT_SECRET_BYTES = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    database_url: str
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
