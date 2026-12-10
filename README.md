# Wiremit Transfers API

A FastAPI service where registered customers send USD to each other from a wallet.

- Fee: 3 % of the amount, minimum $2.00
- Amounts: $10.00 to $1,000.00
- The sender pays the amount plus the fee

## Quickstart

### Option A — with Neon (remote PostgreSQL)

1. Copy `.env.example` to `.env` and fill in your Neon connection strings
   (see [docs/environment.md](docs/environment.md)).
2. Start everything:
   ```bash
   docker compose up --build
   ```
3. The migrate container runs `alembic upgrade head` and seeds the demo data, then the API starts.

### Option B — zero-signup local database

No Neon account needed. A local PostgreSQL 18 container is started automatically:

```bash
docker compose --profile local-db up --build
```

Fill `.env` with the local URLs shown in `.env.example` (the `local-db` profile section).

### Verify

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

## Demo credentials

The seed data creates four customers. All share the demo password:

| Name          | Email                       |
|---------------|-----------------------------|
| Chipo Moyo    | chipo@demo.wiremit.test     |
| Tendai Ncube  | tendai@demo.wiremit.test    |
| Rudo Dube     | rudo@demo.wiremit.test      |
| Farai Zulu    | farai@demo.wiremit.test     |

Password: `Demo-Pass-2026!`

Each customer starts with a $2,500.00 balance. Twelve pre-seeded transfers cover every status
(PENDING, PAID, FAILED, CANCELLED).

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/health` | Health check |
| `POST` | `/transfers` | Create a transfer (requires `Idempotency-Key` header) |
| `GET`  | `/transfers/{id}` | Get a single transfer |
| `GET`  | `/transfers/{id}/events` | Status history for a transfer |
| `PATCH`| `/transfers/{id}/cancel` | Cancel a PENDING transfer |
| `GET`  | `/customers/{id}/transfers` | List transfers (`?status=`, `?direction=sent\|received`, `?limit=`, `?cursor=`) |

Auth endpoints (`POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /me`),
wallet endpoints (`GET /customers/{id}/wallet`, `GET /customers/{id}/wallet/entries`),
and reporting (`GET /customers/{id}/summary`, `GET /fees/quote`, `GET /customers/{id}/recipients`)
are planned for later phases.

Full contract: [docs/api-contract.md](docs/api-contract.md).

## Tests

```bash
# In Docker
docker compose run --rm api pytest

# Locally (needs TEST_DATABASE_URL in .env)
pytest
```

Domain tests (fee calculation, status enum, error codes) run without a database.
Persistence and API tests need a real PostgreSQL instance via `TEST_DATABASE_URL`.

## Demo queries

Run the four SQL queries against the seeded database:

```bash
psql "$DATABASE_URL_UNPOOLED" -f db/queries.sql
```

| Query | What it shows |
|-------|---------------|
| (a)   | PENDING transfers older than 1 hour (oldest first) |
| (b)   | Total amount and fees per customer this month (PENDING + PAID only, because cancelled and failed transfers earn no fee) |
| (c)   | Customers who have never sent a transfer |
| (d)   | Money conservation check: all balances equal all welcome credits |

## Design summary

- **Architecture:** modular monolith — `auth`, `customers`, `wallets`, `transfers`, `reporting`,
  plus `shared`. Each module owns its tables and exposes only an `api.py` to other modules.
- **Layers:** presentation (controllers, DTOs) → service (use cases, `@transactional`) →
  domain (dataclasses, errors, ports) → persistence (SQLAlchemy models, repositories).
- **Money:** `Decimal` in Python, `NUMERIC` in Postgres, two-decimal strings in JSON. Fees are
  computed server-side and stored on the transfer row.
- **Transfer lifecycle:** PENDING → PAID | FAILED | CANCELLED. Only PENDING changes, exactly once,
  via a conditional `UPDATE ... WHERE status = 'PENDING'` plus an event row in one transaction.
- **Idempotency:** `POST /transfers` requires an `Idempotency-Key` header (UUID). Same body
  replays the original response (200 `REPLAYED`); different body returns 409.
- **Response envelope:** every response (except `/health`) uses `{error, status, code, message,
  data, errors, meta}`. Lists add `pagination`. Error codes are stable and part of the contract.

## Stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 async (asyncpg), Alembic, PostgreSQL 18,
pytest, ruff, Docker Compose.

## Project status

Phase 3 complete (Transfers API). Auth, wallets, the async worker and delivery are in progress.
