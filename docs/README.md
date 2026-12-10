# Documentation

Public documentation for the Wiremit Transfers API: for reviewers, for clients calling the API, and
for whoever deploys it.

| File | Contents | Status |
| --- | --- | --- |
| [api-contract.md](api-contract.md) | The v1 contract: conventions, response envelope, error catalog, authentication, pagination, idempotency, every endpoint with examples, resource shapes, transfer lifecycle, demo data, changelog | Written (v1); the API is built to match it |
| [environment.md](environment.md) | Setting up the database (any PostgreSQL; Neon or local) and `.env`, every environment variable, how the app connects | Written |
| `openapi.json` | OpenAPI schema exported from the running code; CI fails if it is out of date | Planned |
| `deployment.md` | Local start, every environment variable, migrations and seed data, reset, hosting notes | Planned |
| `architecture.md` | Modules, layers, diagrams and money flows | Planned |
| `demo.md` | A 10-minute demo script with the commands to run | Planned |
| `adr/` | Short architecture decision records | Planned |

Environment variables are listed with placeholder values in [`../.env.example`](../.env.example).
