"""Run db/seed.sql against DATABASE_URL_UNPOOLED (or DATABASE_URL) and insert credential hashes.

Called by scripts/migrate.sh after Alembic migrations. The seed SQL uses fixed UUIDs
and ON CONFLICT DO NOTHING, so re-running is harmless. Credentials are inserted here
(not in the SQL) because the Argon2id hash must be generated at runtime.
"""

import asyncio
import os
import re
import sys
from pathlib import Path

import asyncpg

DEMO_PASSWORD = "Demo-Pass-2026!"
SEED_PATH = Path(__file__).resolve().parents[1] / "db" / "seed.sql"
CUSTOMER_IDS = [
    "a1000000-0000-0000-0000-000000000001",
    "a1000000-0000-0000-0000-000000000002",
    "a1000000-0000-0000-0000-000000000003",
    "a1000000-0000-0000-0000-000000000004",
]


def _dsn() -> str:
    url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL", "")
    if not url:
        print("DATABASE_URL_UNPOOLED or DATABASE_URL not set", file=sys.stderr)
        sys.exit(1)
    url = re.sub(r"^postgresql\+asyncpg://", "postgresql://", url)
    return url


def _hash_password(password: str) -> str:
    try:
        from argon2 import PasswordHasher
        return PasswordHasher().hash(password)
    except ImportError:
        print("argon2-cffi not installed; credentials will not be seeded", file=sys.stderr)
        return ""


async def _run() -> None:
    dsn = _dsn()
    conn = await asyncpg.connect(dsn)
    try:
        sql = SEED_PATH.read_text(encoding="utf-8")
        sql = re.sub(r"(?m)^\s*BEGIN\s*;", "", sql)
        sql = re.sub(r"(?m)^\s*COMMIT\s*;", "", sql)

        async with conn.transaction():
            already_seeded = await conn.fetchval(
                "SELECT EXISTS (SELECT 1 FROM customers WHERE id = $1)",
                CUSTOMER_IDS[0],
            )
            if already_seeded:
                print("Seed data already present, skipping.")
                return

            for statement in sql.split(";"):
                statement = statement.strip()
                if not statement or statement.startswith("--"):
                    lines = [l for l in statement.splitlines() if l.strip() and not l.strip().startswith("--")]
                    if not lines:
                        continue
                if statement:
                    await conn.execute(statement)

            password_hash = _hash_password(DEMO_PASSWORD)
            if password_hash:
                for cid in CUSTOMER_IDS:
                    await conn.execute(
                        "INSERT INTO credentials (customer_id, password_hash) "
                        "VALUES ($1, $2) ON CONFLICT DO NOTHING",
                        cid,
                        password_hash,
                    )
                print(f"Seeded credentials for {len(CUSTOMER_IDS)} customers.")

        print(f"Seed data loaded from {SEED_PATH.name}.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(_run())
