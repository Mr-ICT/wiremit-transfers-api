# Wiremit Transfers API

A FastAPI service where registered customers send USD to each other from a wallet. Built as a
modular monolith with production-grade correctness: atomic wallet holds, idempotent transfers, an
outbox-driven settlement worker, and a uniform response envelope.

**Live:** https://wiremit-api.onrender.com &middot; [Interactive docs (Swagger)](https://wiremit-api.onrender.com/docs) &middot; [OpenAPI schema](https://wiremit-api.onrender.com/openapi.json)

## Features

- **Customer registration and JWT auth** &mdash; Argon2id password hashing, HS256 tokens (15 min TTL), token revocation on logout
- **Wallet system** &mdash; each customer gets a funded wallet on registration ($2,500 demo balance); real-time balance tracking
- **Money transfers** &mdash; send $10&ndash;$1,000 to any registered customer; 3% fee (minimum $2.00); sender pays amount + fee
- **Idempotent transfer creation** &mdash; `Idempotency-Key` header prevents double-charges on retries or double-clicks
- **Settlement worker** &mdash; background process settles PENDING transfers after a configurable delay; credits recipients and collects fees
- **Transfer cancellation** &mdash; cancel PENDING transfers with an atomic status check; total is refunded instantly
- **Wallet statement** &mdash; full history of holds, refunds, credits and welcome bonuses
- **Monthly summaries** &mdash; async-projected read model of transfer volume per customer per month
- **Recipient directory** &mdash; every registered customer can send to every other; searchable by name
- **Uniform error handling** &mdash; every response follows a typed envelope with stable error codes and field-level validation details

## Where I chose to focus and why

I focused on the **backend**: correctness of the money flow, validation and tests.

**Why:** Wiremit moves real money for real people, so I wanted to get the basics right first. A transfer must never be charged twice, a fee must never be miscalculated, and a cancel must never refund money that has already settled. My background is in QA and user acceptance testing on national government systems, which made me most comfortable proving behaviour with tests before adding features.

In practice that meant:

- **Exact money arithmetic.** All amounts use `Decimal` and are stored as `NUMERIC(12,2)`, never floats. The fee is rounded half-up to the cent, with a USD 2.00 minimum.
- **Database constraints as the last line of defence.** `CHECK` constraints enforce the amount range, the status values and `total = amount + fee`. A composite foreign key guarantees a transfer's recipient belongs to the same customer.
- **Safe state changes.** Cancel uses a single conditional `UPDATE ... WHERE status = 'PENDING'`, so a cancel and a settlement running at the same moment cannot both succeed. The loser gets a `409`.
- **Idempotent transfer creation.** An `Idempotency-Key` header means a retry or a double-click returns the original transfer instead of creating a second one.
- **Clear errors.** Every error returns a consistent JSON body with a stable code and field-level details, so a client can show a useful message.

After the backend worked, I added a small Next.js web client and deployed both, so the reviewers can try the service without installing anything.

## Assumptions

- **Currency and precision.** All amounts are in USD with at most 2 decimal places. An amount like `10.005` is rejected with `400`, not rounded.
- **Amount limits are inclusive.** USD 10.00 and USD 1,000.00 are both allowed.
- **Fee rounding.** 3% of the amount is rounded half-up to the nearest cent, then raised to USD 2.00 if it is lower. The customer pays `amount + fee`.
- **Recipients are other registered customers.** A recipient row links a sender to another customer, and a customer cannot add themselves. To keep the demo simple, every new customer automatically gets every other customer as a saved recipient.
- **Wallets.** The brief does not say where the money comes from, so each customer has a wallet. Registering funds it with a USD 2,500 demo balance. Creating a transfer places a hold for the total, and cancelling refunds it in full.
- **Settlement is simulated.** There is no real payment provider. A background worker settles `PENDING` transfers after a configurable delay (60 seconds by default). Amounts ending in `.13` become `FAILED` so the failure path can be demonstrated. Everything else becomes `PAID`.
- **Authentication.** Transfers belong to a customer, so the API uses JWT login. A customer can only see and act on their own transfers.
- **Only `PENDING` transfers can be cancelled.** Cancelling a `PAID`, `FAILED` or already `CANCELLED` transfer returns `409`.
- **File locations.** `schema.sql`, `queries.sql` and the sample data (`seed.sql`) are in the `db/` folder.

## System architecture

```mermaid
flowchart TB
    Client["Client (Web UI / curl / Swagger)"]
    Client -->|HTTPS| LB["Render (Docker)"]

    subgraph Container["Single Container"]
        direction TB
        API["FastAPI API Server<br/>uvicorn :8000"]
        Worker["Settlement Worker<br/>background process"]
    end

    LB --> API
    LB -.->|health check /health| API

    subgraph DB["PostgreSQL (Neon)"]
        direction LR
        customers["customers<br/>credentials"]
        wallets["wallets<br/>wallet_entries"]
        transfers["transfers<br/>transfer_events<br/>outbox"]
        reporting["customer_monthly_summaries<br/>processed_events"]
    end

    API -->|"reads/writes"| DB
    Worker -->|"polls outbox<br/>settles transfers<br/>updates summaries"| DB
```

### How a transfer flows

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant DB as PostgreSQL
    participant W as Worker

    C->>A: POST /transfers (amount, recipientId, Idempotency-Key)
    A->>DB: BEGIN
    Note over A,DB: 1. Insert transfer (PENDING)<br/>2. Insert transfer_event<br/>3. Insert outbox row<br/>4. Debit sender wallet (conditional UPDATE)
    DB-->>A: COMMIT
    A-->>C: 201 Created (transfer)

    Note over W: ~60 seconds later...
    W->>DB: SELECT outbox FOR UPDATE SKIP LOCKED
    DB-->>W: outbox row
    W->>DB: BEGIN
    Note over W,DB: 1. Update transfer → PAID<br/>2. Credit recipient wallet<br/>3. Credit fee wallet<br/>4. Insert transfer_event<br/>5. Record processed_event<br/>6. Delete outbox row
    DB-->>W: COMMIT
```

### Transfer lifecycle

```mermaid
stateDiagram-v2
    [*] --> PENDING: POST /transfers<br/>(total held from sender)
    PENDING --> PAID: settlement worker<br/>(amount → recipient, fee → fees wallet)
    PENDING --> FAILED: settlement worker<br/>(total refunded to sender)
    PENDING --> CANCELLED: PATCH /cancel<br/>(total refunded to sender)
    PAID --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

- Only `PENDING` transfers change, and each changes exactly once.
- Settlement runs ~60 seconds after creation (`SETTLEMENT_DELAY_SECONDS`).
- The simulated payment provider fails amounts ending in `.13` (e.g. `50.13`).
- Every state change creates a `TransferEvent` for auditability.

## Module architecture

The codebase is a modular monolith with strict boundaries enforced by convention. Each module owns
its database tables and exposes a single `api.py` to other modules.

```mermaid
graph TD
    subgraph shared["shared (kernel + db + web)"]
        kernel["kernel<br/>errors, money, request context"]
        db["db<br/>engine, transactions, outbox, retry"]
        web["web<br/>auth, envelope, pagination, middleware"]
    end

    subgraph modules["Feature Modules"]
        auth["auth<br/>credentials, revoked_tokens"]
        customers["customers<br/>customers, recipients"]
        wallets["wallets<br/>wallets, wallet_entries"]
        transfers["transfers<br/>transfers, transfer_events, outbox"]
        reporting["reporting<br/>customer_monthly_summaries,<br/>processed_events"]
    end

    auth --> customers
    auth --> wallets
    transfers --> customers
    transfers --> wallets
    reporting -.->|reads outbox events| transfers

    modules --> shared
```

### Layers inside each module

```
presentation/controllers/   Thin FastAPI routes — parse request, call service, return DTO
presentation/dto/            Pydantic request/response models
service/                     Use cases, decorated with @transactional
domain/                      Pure Python dataclasses, business rules, error types, ports (Protocol)
persistence/                 SQLAlchemy ORM models, repository implementations
internal/                    Helpers used only inside the module
dependencies.py              FastAPI Depends() wiring
api.py                       The module's public interface for other modules
```

The domain layer has zero framework imports — no FastAPI, Pydantic or SQLAlchemy. Business rules
live here, tested in isolation.

## Project structure

```
wiremit-transfers-api/
├── app/
│   ├── main.py                    # API composition root (FastAPI app factory)
│   ├── worker.py                  # Settlement worker + summary projector
│   ├── cli.py                     # CLI: seed-ledger, rebuild-summaries, demo
│   ├── shared/
│   │   ├── config.py              # Environment config (pydantic-settings)
│   │   ├── kernel/                # Money arithmetic, domain errors, request context
│   │   ├── db/                    # Engine, session, @transactional, outbox, retry
│   │   └── web/                   # Auth middleware, response envelope, pagination
│   └── modules/
│       ├── auth/                  # Registration, login, logout, token revocation
│       ├── customers/             # Customer profiles, recipient directory
│       ├── wallets/               # Wallet balance, entries (holds, refunds, credits)
│       ├── transfers/             # Transfer creation, cancellation, events
│       └── reporting/             # Monthly summary projector
├── db/
│   ├── schema.sql                 # Canonical schema (source of truth)
│   ├── seed.sql                   # Demo data (4 customers, wallets, recipients)
│   └── queries.sql                # Hand-written analytical queries
├── migrations/
│   └── versions/                  # Alembic migrations (0001_baseline, 0002_...)
├── tests/
│   ├── conftest.py                # Shared fixtures (TestClient, EnvelopeClient)
│   ├── modules/                   # Per-module tests (domain, service, persistence, api)
│   ├── shared/                    # Shared layer tests (config, middleware, envelope, ...)
│   ├── scripts/                   # Script tests (commit message checker)
│   └── support/                   # Test helpers (envelope assertions, DB utilities)
├── scripts/
│   ├── start.sh                   # Production startup (migrate → worker → uvicorn)
│   ├── migrate.sh                 # Migration script (alembic + seed + checks)
│   ├── e2e_test.py                # 41-test end-to-end suite
│   ├── check_commit_msg.py        # Git hook: commit message format checker
│   └── demo.http                  # VS Code REST Client demo requests
├── docs/                          # Public documentation (committed)
├── Dockerfile                     # Multi-stage build (python:3.12-slim)
├── docker-compose.yml             # Compose: migrate, api, worker, optional local-db
├── render.yaml                    # Render Blueprint (one-click deploy)
└── requirements.txt               # Pinned dependencies
```

## Quickstart

### Prerequisites

- Docker and Docker Compose
- A PostgreSQL 16+ database (Neon free tier, local container, or any Postgres)

### 1. Clone and configure

```bash
git clone https://github.com/Mr-ICT/wiremit-transfers-api.git
cd wiremit-transfers-api
cp .env.example .env
# Edit .env: set DATABASE_URL and JWT_SECRET
```

### 2. Start everything

```bash
# With an external database (Neon, Supabase, etc.)
docker compose up --build

# Or with a local PostgreSQL container (no sign-up needed)
docker compose --profile local-db up --build
```

This runs migrations, seeds demo data, starts the API on port 8000, and launches the settlement
worker.

### 3. Verify

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

### 4. Log in with a demo customer

```bash
curl -s http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"chipo@demo.wiremit.test","password":"Demo-Pass-2026!"}' \
  | python -m json.tool
```

## API endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | — | Health check |
| `POST` | `/auth/register` | — | Create account + wallet + recipients |
| `POST` | `/auth/login` | — | Log in, get JWT |
| `POST` | `/auth/logout` | Bearer | Revoke token |
| `GET` | `/me` | Bearer | Current customer profile + balance |
| `GET` | `/customers/{id}/recipients` | Bearer | Paginated recipient list (searchable) |
| `GET` | `/fees/quote?amount=100` | Bearer | Fee preview before sending |
| `POST` | `/transfers` | Bearer + Idempotency-Key | Create transfer (holds funds) |
| `GET` | `/transfers/{id}` | Bearer | Transfer details |
| `GET` | `/transfers/{id}/events` | Bearer | Transfer audit trail |
| `PATCH` | `/transfers/{id}/cancel` | Bearer | Cancel PENDING transfer (refunds funds) |
| `GET` | `/customers/{id}/transfers` | Bearer | Paginated transfer history (filterable) |
| `GET` | `/customers/{id}/wallet` | Bearer | Wallet balance |
| `GET` | `/customers/{id}/wallet/entries` | Bearer | Paginated wallet statement |
| `GET` | `/customers/{id}/summary?month=2026-12` | Bearer | Monthly transfer summary |

Full contract with examples, error codes and resource shapes: [docs/api-contract.md](docs/api-contract.md).

## Interactive API documentation

| URL | Interface |
| --- | --- |
| `/docs` | Swagger UI — try endpoints in the browser |
| `/redoc` | ReDoc — alternative read-only view |
| `/openapi.json` | Raw OpenAPI 3.1 schema |

**To authenticate in Swagger UI:**

1. Call `POST /auth/login` with a demo customer's credentials.
2. Copy the `accessToken` from the response.
3. Click **Authorize** (top right), paste `Bearer <token>`, click **Authorize**.
4. All subsequent "Try it out" calls include the token.

## Key design decisions

### Atomic wallet holds

Balance is debited with a conditional UPDATE — no locks, no race conditions:

```sql
UPDATE wallets SET balance = balance - :total
WHERE customer_id = :id AND balance >= :total
RETURNING balance
```

No row returned means `409 INSUFFICIENT_FUNDS`. Two concurrent sends from the same wallet: one wins,
one gets 409. The balance can never go negative.

### Outbox pattern

`POST /transfers` writes the transfer, event, outbox row and wallet hold in one transaction. No
half-saved transfers, no background tasks in the request path. The worker polls with
`SELECT ... FOR UPDATE SKIP LOCKED` and settles after a configurable delay.

### Exactly-once effects

Each consumer (`settlement`, `reporting`) records `(consumer, event_id)` in `processed_events`
in the same transaction as its effect. A crash rolls everything back; a redelivered event hits the
unique constraint and is skipped.

### JWT authentication

Argon2id password hashing, HS256 tokens with a 15-minute lifetime, no refresh tokens. Logout
revokes the token's `jti` in `revoked_tokens`. The login endpoint returns the same 401 for both
wrong email and wrong password.

### Response envelope

Every endpoint returns `{error, status, code, message, data, errors, meta}`. Error codes are
stable, part of the contract, and never change meaning. Clients switch on `code`, never on
`message`.

See [docs/adr/](docs/adr/) for the full architecture decision records.

## Demo credentials

All seeded customers use password `Demo-Pass-2026!` and start with $2,500.00 USD.

| Name | Email |
| --- | --- |
| Chipo Moyo | `chipo@demo.wiremit.test` |
| Tendai Ncube | `tendai@demo.wiremit.test` |
| Rudo Dube | `rudo@demo.wiremit.test` |
| Farai Sibanda | `farai@demo.wiremit.test` |

## Tests

### Unit and integration tests (pytest)

```bash
# In Docker (recommended)
docker compose run --rm api pytest

# Locally (requires Python 3.12 + pip install -r requirements.txt)
pytest
```

**Test coverage by area:**

| Area | What's tested |
| --- | --- |
| `tests/shared/kernel/` | Money arithmetic, domain errors, use case decorator |
| `tests/shared/db/` | Database engine config, transaction decorator, retry logic |
| `tests/shared/web/` | Response envelope, error catalog, pagination, health endpoint, body size limit |
| `tests/shared/` | Config validation, middleware, logging, route contract compliance |
| `tests/modules/transfers/domain/` | Transfer entities, domain errors, idempotency rules |
| `tests/modules/transfers/api/` | Fee quote endpoint (9 tests), transfer creation (7 tests) |
| `tests/modules/customers/persistence/` | Customer and recipient repository integration |
| `tests/scripts/` | Commit message format checker |

### End-to-end test suite (41 tests)

The E2E suite exercises every endpoint against a running server in a realistic user-flow order:

```bash
# Against local
PYTHONPATH=. python scripts/e2e_test.py

# Against production
PYTHONPATH=. python scripts/e2e_test.py --base-url https://wiremit-api.onrender.com
```

**What the E2E suite covers:**

| Category | Tests |
| --- | --- |
| Health | Health check responds |
| Auth | Register, duplicate email (409), wrong password (401), login, token, profile, logout, token revocation |
| Recipients | Cross-customer recipient listing |
| Wallet | Welcome credit balance, wallet entries |
| Fees | Quote at 3% with minimum $2.00; below-minimum and above-maximum amounts rejected |
| Transfers | Create transfer, idempotent replay (200 REPLAYED), key reuse with different body (409), missing key, amount validation |
| Balance | Balance reduced by hold (amount + fee) after transfer |
| Events | Transfer event trail (toStatus = PENDING) |
| Cancel | Cancel succeeds, double cancel returns 409, balance refunded |
| Summary | Monthly summary endpoint responds |
| Cross-customer | Recipient can see transfer they received |
| Seeded data | Demo user Chipo can log in with correct balance |
| Envelope | Error and success response shapes match the contract |

## Environment variables

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | yes | — | PostgreSQL connection string |
| `JWT_SECRET` | yes | — | Signs JWT tokens (min 32 bytes) |
| `APP_ENV` | no | `development` | `development`, `test` or `production` |
| `JWT_TTL_SECONDS` | no | `900` | Access token lifetime |
| `WORKER_POLL_SECONDS` | no | `2` | Worker outbox poll interval |
| `SETTLEMENT_DELAY_SECONDS` | no | `60` | Delay before settling PENDING transfers |
| `DEMO_STARTING_BALANCE` | no | `2500.00` | Starting balance for new customers |
| `LOG_LEVEL` | no | `INFO` | Python log level |

See `.env.example` for a complete template. Full setup guide: [docs/environment.md](docs/environment.md).

## Deployment

### Render (current)

The repo includes a `render.yaml` Blueprint for one-click deployment:

1. Connect the GitHub repo in [Render Dashboard](https://dashboard.render.com) → **New** → **Blueprint**.
2. Set `DATABASE_URL` and `JWT_SECRET`.
3. Click **Apply**.

Render auto-deploys on every push to `main`. The single container runs migrations at startup, then
launches the worker in the background and uvicorn in the foreground.

Full deployment guide: [docs/deployment.md](docs/deployment.md).

### Docker Compose (local)

```bash
docker compose up --build                      # external database
docker compose --profile local-db up --build   # local PostgreSQL container
```

## Stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.12 |
| Framework | FastAPI |
| Validation | Pydantic v2 |
| ORM | SQLAlchemy 2.0 async (asyncpg) |
| Migrations | Alembic |
| Database | PostgreSQL 18 (Neon serverless) |
| Auth | Argon2id (argon2-cffi), PyJWT (HS256) |
| Testing | pytest, httpx |
| Linting | ruff, import-linter |
| Security | pip-audit |
| Container | Docker (multi-stage, python:3.12-slim) |
| Orchestration | Docker Compose |
| Hosting | Render (free tier) |

## Documentation

| Document | Contents |
| --- | --- |
| [docs/api-contract.md](docs/api-contract.md) | Full v1 API contract: conventions, envelope, errors, auth, pagination, idempotency, endpoints, resource shapes, lifecycle, demo data |
| [docs/architecture.md](docs/architecture.md) | System overview, module dependency diagram, layer structure, key patterns |
| [docs/environment.md](docs/environment.md) | Database setup (Neon / local / any Postgres), environment variables, connection handling |
| [docs/deployment.md](docs/deployment.md) | Local start, Render Blueprint setup, CI/CD, production notes |
| [docs/demo.md](docs/demo.md) | 10-minute demo script with CLI commands |
| [docs/adr/](docs/adr/) | Architecture decision records (modular monolith, wallet holds, outbox, JWT auth, response envelope) |

## What's next

- Full double-entry ledger (debit/credit pairs instead of signed entries)
- Refresh tokens or session-based auth for longer-lived sessions
- Real payment provider integration (replace the simulated .13-failure rule)
- Rate limiting and request throttling
- Notification system (email/push on transfer status changes)
