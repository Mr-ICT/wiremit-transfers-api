# Environment and database setup

The API runs in Docker and works with **any PostgreSQL 16 or newer**: a hosted database such as
Neon, a Postgres server you already have, or the optional local container in this repo. Everything
is configured through connection URLs in `.env`.

## 1. Choose a database

### Option A: local Postgres in Docker (no sign-up)

Nothing to create. Use these values in `.env` and start with the `local-db` profile (step 3):

```dotenv
POSTGRES_USER=wiremit
POSTGRES_PASSWORD=change-me
POSTGRES_DB=wiremit
DATABASE_URL=postgresql://wiremit:change-me@db:5432/wiremit
DATABASE_POOLER=false
TEST_DATABASE_URL=postgresql://wiremit:change-me@db:5432/wiremit_test
```

### Option B: Neon (what this project uses)

1. Create a free project at https://console.neon.tech and a database named `wiremit`.
2. Optionally create branches `dev` (development) and `test` (the test suite) so the data never mixes.
3. Under **Connect**, copy the **pooled** URL (host contains `-pooler`) and the **direct** URL.

```bash
# the same with the Neon CLI
neon databases create --name wiremit
neon branches create --name dev
neon branches create --name test
neon cs dev  --database-name wiremit --pooled   # DATABASE_URL (with DATABASE_POOLER=true)
neon cs dev  --database-name wiremit            # DATABASE_URL_UNPOOLED
neon cs test --database-name wiremit            # TEST_DATABASE_URL
```

### Option C: any other PostgreSQL

Put its URL in `DATABASE_URL`. If you connect through a transaction-mode pooler (PgBouncer, a
Supabase pooler), set `DATABASE_POOLER=true` and put the direct URL in `DATABASE_URL_UNPOOLED`. Some older
PgBouncer versions also need unique prepared-statement names; Neon's pooler does not.

## 2. Create `.env`

Copy `.env.example` to `.env` and fill it in. Paste URLs exactly as your provider gives them,
including any `?sslmode=require`; the app converts them for its async driver. `.env` is
git-ignored: never commit it or share its values.

| Variable | Required | Example / default | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | yes | `postgresql://user:pass@host:5432/wiremit?sslmode=require` | Used by the API and the worker at runtime |
| `DATABASE_POOLER` | no | `false` | `true` when `DATABASE_URL` goes through a transaction-mode pooler (for example Neon's pooled URL). Turns off prepared-statement caching |
| `DATABASE_URL_UNPOOLED` | no | defaults to `DATABASE_URL` | Direct URL for migrations, seeding, CLI commands and `psql`. Set it when `DATABASE_URL` goes through a pooler |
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

The one-shot `migrate` service applies migrations (using `DATABASE_URL_UNPOOLED`), waiting up to
60 seconds for the database to accept connections; then `api` starts on http://localhost:8000.
Check it with `curl http://localhost:8000/health`, which returns `{"status":"ok"}`, or a 503 if the
database is unreachable. Loading the demo data and the settlement `worker` are being added.

| Task | Command |
| --- | --- |
| Run the tests | `docker compose run --rm api pytest` (uses `TEST_DATABASE_URL`) |
| Run the Task 1 queries | `psql "$DATABASE_URL_UNPOOLED" -f db/queries.sql` |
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
- With `DATABASE_POOLER=true` the app turns off prepared-statement caching, which transaction-mode
  poolers do not support.
- Serverless databases such as Neon pause when idle; the first request after a pause can take a
  second or two.

## CI and production

- **CI** (GitHub Actions) runs migrations and the tests against a plain PostgreSQL service
  container. It needs no secrets and no cloud database.
- **Production** uses a Neon database. Its connection URLs are set in the hosting provider's
  environment settings, never in the repository.
