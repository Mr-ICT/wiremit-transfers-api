from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.shared.config import (
    MIN_JWT_SECRET_BYTES,
    Settings,
    asyncpg_connection,
    get_settings,
)

DB_URL = "postgresql+asyncpg://user:pass@localhost:5432/db"
GOOD_SECRET = "s" * MIN_JWT_SECRET_BYTES


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "DATABASE_URL",
        "DATABASE_URL_UNPOOLED",
        "DATABASE_POOLER",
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
    assert settings.database_url.get_secret_value() == DB_URL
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


NEON_POOLED = (
    "postgresql://u:p@ep-x-pooler.eu.aws.neon.tech/wiremit?sslmode=require&channel_binding=require"
)
NEON_DIRECT = (
    "postgresql://u:p@ep-x.eu.aws.neon.tech/wiremit?sslmode=require&channel_binding=require"
)
CACHES_OFF = {"statement_cache_size": 0, "prepared_statement_cache_size": 0}


def test_neon_pooled_url_gets_tls_and_caches_off() -> None:
    url, args = asyncpg_connection(NEON_POOLED, pooler=True)
    assert url == "postgresql+asyncpg://u:p@ep-x-pooler.eu.aws.neon.tech/wiremit"
    assert args == {"ssl": "require"} | CACHES_OFF


def test_neon_direct_url_gets_tls_and_keeps_caches() -> None:
    url, args = asyncpg_connection(NEON_DIRECT)
    assert url == "postgresql+asyncpg://u:p@ep-x.eu.aws.neon.tech/wiremit"
    assert args == {"ssl": "require"}


def test_plain_local_url_connects_without_tls() -> None:
    url, args = asyncpg_connection("postgres://postgres:postgres@localhost:5432/wiremit")
    assert url == "postgresql+asyncpg://postgres:postgres@localhost:5432/wiremit"
    assert args == {"ssl": False}


def test_sslmode_disable_turns_tls_off_and_drops_other_params() -> None:
    url, args = asyncpg_connection("postgresql://u:p@db:5432/wiremit?sslmode=disable&options=x")
    assert url == "postgresql+asyncpg://u:p@db:5432/wiremit"
    assert args == {"ssl": False}


@pytest.mark.parametrize("mode", ["verify-ca", "verify-full", "prefer", "allow"])
def test_other_tls_modes_pass_through(mode: str) -> None:
    assert asyncpg_connection(f"postgresql://u:p@h/db?sslmode={mode}")[1] == {"ssl": mode}


def test_rejects_unknown_sslmode() -> None:
    with pytest.raises(ValueError, match="sslmode"):
        asyncpg_connection("postgresql://u:p@h/db?sslmode=bogus")


def test_rejects_other_schemes() -> None:
    with pytest.raises(ValueError, match="postgres"):
        asyncpg_connection("mysql://u:p@h/db")


def test_unpooled_url_defaults_to_database_url() -> None:
    settings = make(database_url=DB_URL, jwt_secret=GOOD_SECRET)
    assert settings.database_url_unpooled.get_secret_value() == DB_URL
    assert settings.database_pooler is False


def test_unpooled_url_and_pooler_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", NEON_POOLED)
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", NEON_DIRECT)
    monkeypatch.setenv("DATABASE_POOLER", "true")
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.database_url_unpooled.get_secret_value() == NEON_DIRECT
    assert settings.database_pooler is True


def test_unpooled_url_defaults_when_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.database_url_unpooled.get_secret_value() == DB_URL


def test_secrets_and_database_passwords_are_hidden_in_repr() -> None:
    url = "postgresql://user:db-password-123@localhost:5432/db"
    settings = make(database_url=url, test_database_url=url, jwt_secret=GOOD_SECRET)
    assert GOOD_SECRET not in repr(settings)
    assert "db-password-123" not in repr(settings)
    assert "db-password-123" not in str(settings)


@pytest.mark.parametrize("field", ["database_url", "database_url_unpooled", "test_database_url"])
def test_invalid_urls_fail_when_settings_load(field: str) -> None:
    values = {"database_url": DB_URL, "jwt_secret": GOOD_SECRET, field: "mysql://u:p@h/db"}
    with pytest.raises(ValidationError, match="postgres"):
        make(**values)


@pytest.mark.parametrize("param", ["sslrootcert", "sslcert", "sslkey", "sslpassword", "sslcrl"])
def test_rejects_tls_file_params_instead_of_dropping_them(param: str) -> None:
    with pytest.raises(ValueError, match=param):
        asyncpg_connection(f"postgresql://u:p@h/db?sslmode=verify-full&{param}=/x")


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    monkeypatch.chdir("/")  # no .env file here
    assert get_settings() is get_settings()
