# Environment and database setup

The API runs in Docker and works with **any PostgreSQL 16 or newer**: a hosted database such as
Neon, Supabase or RDS, a Postgres server you already have, or the optional local container in this
repo. Everything is configured through a single `DATABASE_URL` in `.env`.

## 1. Choose a database

### Option A: local Postgres in Docker (no sign-up)

Nothing to create. Use these values in `.env` and start with the `local-db` profile (step 3):

```dotenv
POSTGRES_USER=wiremit
POSTGRES_PASSWORD=change-me
POSTGRES_DB=wiremit
DATABASE_URL=postgresql://wiremit:change-me@db:5432/wiremit
TEST_DATABASE_URL=postgresql://wiremit:change-me@db:5432/wiremit_test
```

### Option B: Neon

1. Create a free project at https://console.neon.tech and a database named `wiremit`.
2. Under **Connect**, copy the connection URL.

```bash
# or with the Neon CLI
neon databases create --name wiremit
neon cs dev --database-name wiremit   # DATABASE_URL
```

### Option C: any other PostgreSQL

Put its connection URL in `DATABASE_URL`. Pooled and direct URLs both work — the app disables
prepared-statement caching automatically, so it is safe behind PgBouncer or any other
transaction-mode pooler.

## 2. Create `.env`

Copy `.env.example` to `.env` and fill it in. Paste the URL exactly as your provider gives it,
including any `?sslmode=require`; the app converts it for its async driver. `.env` is
git-ignored: never commit it or share its values.

| Variable | Required | Example / default | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | yes | `postgresql://user:pass@host:5432/wiremit?sslmode=require` | Used by the API, worker, migrations, seed and CLI |
| `TEST_DATABASE_URL` | for tests | a separate database | The test suite creates and truncates tables here. It must not be the same as `DATABASE_URL` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | only for option A | `wiremit`, `change-me`, `wiremit` | Configure the optional local `db` container |
| `JWT_SECRET` | yes | `python -c "import secrets; print(secrets.token_urlsafe(48))"` | Signs access tokens. The app refuses to start if it is shorter than 32 bytes |
| `JWT_TTL_SECONDS` | no | `900` | Access token lifetime (15 minutes) |
| `WORKER_POLL_SECONDS` | no | `2` | How often the settlement worker polls the outbox |
| `SETTLEMENT_DELAY_SECONDS` | no | `60` | How long a transfer stays PENDING before the worker settles it |
| `DEMO_STARTING_BALANCE` | no | `2500.00` | Wallet balance given to each new customer |

## 3. Run it

```bash
docker compose up --build                      # options B and C: your own database
docker compose --profile local-db up --build   # option A: also starts the local Postgres container
```

The one-shot `migrate` service applies migrations, waiting up to 60 seconds for the database to
accept connections; then `api` starts on http://localhost:8000.
Check it with `curl http://localhost:8000/health`, which returns `{"status":"ok"}`, or a 503 if the
database is unreachable.

| Task | Command |
| --- | --- |
| Run the tests | `docker compose run --rm api pytest` (uses `TEST_DATABASE_URL`) |
| Run the Task 1 queries | `psql "$DATABASE_URL" -f db/queries.sql` |
| Start again with an empty database | option A: `docker compose --profile local-db down -v`; Neon: reset the branch from its parent; then run again |

## How the app connects

- `postgresql://` and `postgres://` URLs are converted to the async driver's form, and query
  parameters it does not understand are removed.
- TLS follows the URL: `sslmode=require` (or `verify-ca`/`verify-full`) turns it on; no `sslmode`
  or `sslmode=disable` connects without it, which is fine for a local database.
- `verify-ca`/`verify-full` check the server certificate against a root certificate in
  `~/.postgresql/root.crt` (or `PGSSLROOTCERT`). Certificate file parameters in the URL
  (`sslrootcert`, `sslcert`, `sslkey`, `sslpassword`, `sslcrl`) are not supported yet: the app
  refuses to start rather than silently ignore them.
- Prepared-statement caching is always off, so the same URL works behind a transaction-mode
  pooler (PgBouncer, Neon pooler, Supabase pooler) or connected directly.
- Serverless databases such as Neon pause when idle; the first request after a pause can take a
  second or two.

## CI and production

- **CI** (GitHub Actions) runs migrations and the tests against a plain PostgreSQL service
  container. It needs no secrets and no cloud database.
- **Production** uses a hosted database. Its connection URL is set in the hosting provider's
  environment settings, never in the repository.
