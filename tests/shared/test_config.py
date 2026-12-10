from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.shared.config import (
    MIN_JWT_SECRET_BYTES,
    Settings,
    get_settings,
    is_pooled_url,
    to_asyncpg_url,
)

DB_URL = "postgresql+asyncpg://user:pass@localhost:5432/db"
GOOD_SECRET = "s" * MIN_JWT_SECRET_BYTES


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "DATABASE_URL",
        "DATABASE_URL_UNPOOLED",
        "TEST_DATABASE_URL",
        "JWT_SECRET",
        "JWT_TTL_SECONDS",
        "WORKER_POLL_SECONDS",
        "SETTLEMENT_DELAY_SECONDS",
        "DEMO_STARTING_BALANCE",
    ):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()


def make(**env: str) -> Settings:
    return Settings(_env_file=None, **env)  # type: ignore[arg-type]


def test_defaults_match_env_example() -> None:
    settings = make(database_url=DB_URL, jwt_secret=GOOD_SECRET)
    assert settings.jwt_ttl_seconds == 900
    assert settings.worker_poll_seconds == 2
    assert settings.settlement_delay_seconds == 60
    assert settings.demo_starting_balance == Decimal("2500.00")


def test_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    monkeypatch.setenv("SETTLEMENT_DELAY_SECONDS", "0")
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.database_url == DB_URL
    assert settings.settlement_delay_seconds == 0


def test_rejects_jwt_secret_shorter_than_32_bytes() -> None:
    with pytest.raises(ValidationError, match="at least 32 bytes"):
        make(database_url=DB_URL, jwt_secret="s" * (MIN_JWT_SECRET_BYTES - 1))


def test_counts_secret_length_in_bytes_not_characters() -> None:
    # 16 two-byte characters = 32 bytes
    make(database_url=DB_URL, jwt_secret="é" * 16)


@pytest.mark.parametrize("missing", ["database_url", "jwt_secret"])
def test_required_values_must_be_present(missing: str) -> None:
    values = {"database_url": DB_URL, "jwt_secret": GOOD_SECRET}
    del values[missing]
    with pytest.raises(ValidationError):
        make(**values)


def test_to_asyncpg_url_converts_neon_url() -> None:
    url = "postgresql://u:p@ep-x-pooler.eu.aws.neon.tech/wiremit?sslmode=require&channel_binding=require"
    assert to_asyncpg_url(url) == "postgresql+asyncpg://u:p@ep-x-pooler.eu.aws.neon.tech/wiremit"


def test_to_asyncpg_url_accepts_short_scheme() -> None:
    assert to_asyncpg_url("postgres://u:p@h:5432/db").startswith("postgresql+asyncpg://u:p@h:5432/")


def test_to_asyncpg_url_rejects_other_schemes() -> None:
    with pytest.raises(ValueError):
        to_asyncpg_url("mysql://u:p@h/db")


@pytest.mark.parametrize(
    ("url", "pooled"),
    [
        ("postgresql://u:p@ep-x-pooler.eu.aws.neon.tech/db", True),
        ("postgresql://u:p@ep-x.eu.aws.neon.tech/db", False),
        ("postgresql://u:p@localhost/db", False),
    ],
)
def test_is_pooled_url(url: str, pooled: bool) -> None:
    assert is_pooled_url(url) is pooled


def test_secret_is_hidden_in_repr() -> None:
    settings = make(database_url=DB_URL, jwt_secret=GOOD_SECRET)
    assert GOOD_SECRET not in repr(settings)


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    monkeypatch.chdir("/")  # no .env file here
    assert get_settings() is get_settings()
