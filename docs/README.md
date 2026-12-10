# Documentation

Public documentation for the Wiremit Transfers API: for reviewers, for clients calling the API, and
for whoever deploys it.

| File | Contents |
| --- | --- |
| [api-contract.md](api-contract.md) | The v1 contract: conventions, response envelope, error catalog, authentication, pagination, idempotency, every endpoint with examples, resource shapes, transfer lifecycle, demo data, changelog |
| [environment.md](environment.md) | Setting up the database (any PostgreSQL; Neon or local) and `.env`, every environment variable, `APP_ENV` modes, how the app connects |
| [deployment.md](deployment.md) | Local start, environment variables, migrations and seed data, Neon branch reset, hosting notes |
| [architecture.md](architecture.md) | System overview diagram, modules, layers, key patterns (outbox, settlement, exactly-once, wallet holds, summary read model, response envelope) |
| [demo.md](demo.md) | A 10-minute demo script: setup, seeded customers, step-by-step walkthrough, CLI commands |
| [adr/](adr/) | Architecture decision records: modular monolith, wallet holds, outbox worker, JWT auth, response envelope |

Environment variables are listed with placeholder values in [`../.env.example`](../.env.example).

## Configuration

The app uses two key environment variables:

- **`DATABASE_URL`** — a single PostgreSQL connection string for everything (API, worker, migrations, seed, CLI, tests)
- **`APP_ENV`** — `development` (default), `test`, or `production`

See [environment.md](environment.md) for the full list.
