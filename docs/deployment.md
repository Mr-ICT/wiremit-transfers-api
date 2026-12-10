# Deployment

## Local start

```bash
# 1. Copy .env.example to .env and fill in the values
cp .env.example .env

# 2. Start everything (migrations, API and worker)
docker compose up --build

# Without Neon — start a local PostgreSQL container too:
docker compose --profile local-db up --build
```

The `migrate` service runs Alembic migrations, seeds demo data, checks the wallet conservation
invariant and rebuilds monthly summaries. The `api` and `worker` services start only after it
succeeds.

- API: http://localhost:8000
- Health: http://localhost:8000/health
- OpenAPI docs: http://localhost:8000/docs

## Environment variables

| Variable | Required | Description |
| --- | --- | --- |
| `DATABASE_URL` | yes | PostgreSQL connection string for the API and worker (pooled URL for Neon) |
| `DATABASE_URL_UNPOOLED` | no | Direct connection for migrations, seed and CLI commands. Defaults to `DATABASE_URL` |
| `DATABASE_POOLER` | no | Set to `true` when `DATABASE_URL` is a PgBouncer/Neon pooled URL |
| `TEST_DATABASE_URL` | no | Direct connection for pytest |
| `JWT_SECRET` | yes | At least 32 bytes; the app refuses to start otherwise |
| `SETTLEMENT_DELAY_SECONDS` | no | How long a PENDING transfer waits before settlement (default 60) |
| `DEMO_STARTING_BALANCE` | no | Starting wallet balance for new customers (default 2500.00) |
| `LOG_LEVEL` | no | Python log level (default INFO) |

See `.env.example` for a template with placeholders.

## Migrations

```bash
# Run inside the container
docker compose exec api alembic upgrade head

# Or run the full migrate script (alembic + seed + ledger check + rebuild summaries)
docker compose run --rm migrate
```

## Neon branch reset

To start from a clean database:

```bash
neon branches reset dev --parent
docker compose up --build
```

## Railway deployment

The API is hosted on Railway with the Neon `production` branch as the database.

1. Create a Railway project with two services from the same repo:
   - **api**: default command (`uvicorn ...`)
   - **worker**: custom start command `python -m app.worker`
2. Add a one-off deploy command for migrations: `sh scripts/migrate.sh`
3. Set environment variables in Railway (never in the repo):
   - `DATABASE_URL` — Neon pooled connection string
   - `DATABASE_URL_UNPOOLED` — Neon direct connection string
   - `DATABASE_POOLER=true`
   - `JWT_SECRET` — a fresh 32+ byte secret
   - `SETTLEMENT_DELAY_SECONDS=60`
4. Deploy. The health check at `/health` confirms the API is running.

## Production notes

- The `production` Neon branch is never touched by local work or tests.
- Connection strings and secrets are set in Railway, never committed.
- The same Docker image runs the API, worker and CLI — the entrypoint command selects the mode.
