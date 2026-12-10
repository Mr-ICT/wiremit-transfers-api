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
| `APP_ENV` | no | `development` (default), `test` or `production` |
| `DATABASE_URL` | yes | PostgreSQL connection string — used by the API, worker, migrations, seed, CLI and tests |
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

## Render deployment (recommended)

The repo includes a `render.yaml` blueprint that creates a single web service running both the API
and the settlement worker in one container (the free plan does not support separate worker services).

**Live:** https://wiremit-api.onrender.com

### One-click setup

1. Push the repo to GitHub.
2. Go to [Render Dashboard](https://dashboard.render.com) → **New** → **Blueprint**.
3. Connect the GitHub repo (`wiremit-transfers-api`).
4. Render reads `render.yaml` and shows one service: **wiremit-api**.
5. Set the environment variables Render marks as "needs value":
   - `DATABASE_URL` — your Neon (or any PostgreSQL) connection string
   - `JWT_SECRET` — Render auto-generates one, or set your own (at least 32 bytes)
6. Click **Apply**. Render builds the Docker image and starts the service.

### What runs

| Service | Type | Startup | Port |
| --- | --- | --- | --- |
| wiremit-api | Web (Docker) | `scripts/start.sh` → migrations → worker (background) → uvicorn | 8000 |

The startup script (`scripts/start.sh`) runs in order:
1. `scripts/migrate.sh` — Alembic migrations, seed data, ledger check, rebuild summaries
2. `python -m app.worker &` — settlement worker in the background
3. `exec uvicorn ...` — API server in the foreground

### CI/CD

Render auto-deploys on every push to `main`. No GitHub Actions needed — Render watches the repo
and rebuilds the Docker image on each push.

### Manual deploy

If auto-deploy is off, trigger a deploy from the Render dashboard or with the Render CLI:

```bash
render deploys create <service-id>
```

## Production notes

- The `production` Neon branch is never touched by local work or tests.
- Connection strings and secrets are set in Render, never committed.
- The same Docker image runs the API, worker and CLI — the startup command selects the mode.
- Health check: Render pings `/health` to verify the API is up.
- Free plan services spin down after 15 minutes of inactivity; first request after idle takes ~30s.
