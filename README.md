# Wiremit Transfers API

A FastAPI service where registered customers send USD to each other from a wallet. Built as a
modular monolith with production-grade correctness: atomic wallet holds, idempotent transfers, an
outbox-driven settlement worker, and a uniform response envelope.

- Fee: 3% of the amount, minimum $2.00
- Amounts: $10.00 to $1,000.00
- The sender pays the amount plus the fee

## Quickstart

```bash
# 1. Copy .env.example to .env and fill in your database credentials + JWT_SECRET
cp .env.example .env

# 2. Start everything (migrations, API, worker)
docker compose up --build

# Without Neon — start a local PostgreSQL container too:
docker compose --profile local-db up --build

# 3. Verify
curl http://localhost:8000/health
# {"status":"ok"}
```

Log in with a seeded customer:

```bash
curl -s http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"chipo@demo.wiremit.test","password":"Demo-Pass-2026!"}' | python -m json.tool
```

## Demo credentials

All seeded customers use password `Demo-Pass-2026!` and start with $2,500.00.

| Name | Email |
| --- | --- |
| Chipo Moyo | chipo@demo.wiremit.test |
| Tendai Ncube | tendai@demo.wiremit.test |
| Rudo Dube | rudo@demo.wiremit.test |
| Farai Sibanda | farai@demo.wiremit.test |

## Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | — | Health check |
| `POST` | `/auth/register` | — | Create account |
| `POST` | `/auth/login` | — | Log in, get JWT |
| `POST` | `/auth/logout` | Bearer | Revoke token |
| `GET` | `/me` | Bearer | Current customer |
| `GET` | `/customers/{id}/recipients` | Bearer | List recipients |
| `GET` | `/fees/quote` | Bearer | Fee quote |
| `POST` | `/transfers` | Bearer + Idempotency-Key | Create transfer |
| `GET` | `/transfers/{id}` | Bearer | Get transfer |
| `GET` | `/transfers/{id}/events` | Bearer | Transfer events |
| `PATCH` | `/transfers/{id}/cancel` | Bearer | Cancel transfer |
| `GET` | `/customers/{id}/transfers` | Bearer | List transfers |
| `GET` | `/customers/{id}/wallet` | Bearer | Wallet balance |
| `GET` | `/customers/{id}/wallet/entries` | Bearer | Wallet statement |
| `GET` | `/customers/{id}/summary` | Bearer | Monthly summary |

Full contract: [docs/api-contract.md](docs/api-contract.md). Interactive docs at `/docs`.

## Architecture

Modular monolith: five feature modules (`auth`, `customers`, `wallets`, `transfers`, `reporting`)
plus `shared`. Each module owns its tables and exposes only an `api.py` to other modules.

```
app/main.py          API composition root (FastAPI)
app/worker.py        Settlement worker + summary projector
app/cli.py           CLI: seed-ledger, rebuild-summaries, export-openapi, demo
app/modules/         auth, customers, wallets, transfers, reporting
app/shared/          kernel (errors, money), db (engine, transactions, outbox), web (auth, envelope)
```

See [docs/architecture.md](docs/architecture.md) and [docs/adr/](docs/adr/) for design decisions.

## Key decisions

- **Wallet holds**: a single conditional `UPDATE ... WHERE balance >= :total` debits the wallet
  atomically. Two concurrent sends from the same wallet: one wins, one gets 409. The balance can
  never go negative.
- **Outbox pattern**: `POST /transfers` writes the transfer, event, outbox row and wallet hold in
  one transaction. The worker polls with `SKIP LOCKED` and settles after a configurable delay.
- **Exactly-once effects**: `processed_events` keyed by `(consumer, event_id)` in the same
  transaction as the settlement or summary update. Crash = rollback; redelivery = skip.
- **JWT auth**: Argon2id passwords, HS256 tokens (15 min, no refresh), revocation via
  `revoked_tokens`. Same 401 for wrong email and wrong password.
- **Response envelope**: every endpoint returns `{error, status, code, message, data, errors, meta}`.
  Error codes are stable and part of the [contract](docs/api-contract.md).

## Demo

```bash
# Idempotency: same key twice → one transfer, second REPLAYED
docker compose exec api python -m app.cli demo idempotency

# Race condition: two parallel sends from an almost-empty wallet
docker compose exec api python -m app.cli demo race

# Conservation check: sum of balances = sum of welcome credits
docker compose exec api python -m app.cli seed-ledger
```

Full demo script: [docs/demo.md](docs/demo.md). VS Code REST Client: `scripts/demo.http`.

## Tests

```bash
docker compose run --rm api pytest

# or locally
pytest
```

## Stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 async (asyncpg), Alembic, PostgreSQL 18,
Argon2id (argon2-cffi), PyJWT, pytest, ruff, import-linter, Docker Compose.

## What's next

- Full double-entry ledger (debit/credit pairs instead of signed entries)
- Refresh tokens or session-based auth for longer-lived sessions
- Real payment provider integration (replace the simulated .13-failure rule)
- Rate limiting and request throttling
- Notification system (email/push on transfer status changes)
