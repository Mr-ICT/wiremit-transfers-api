# Wiremit Transfers API

A FastAPI service where registered customers send USD to each other from a wallet.

- Fee: 3% of the amount, minimum 2.00
- Amounts: 10.00 to 1,000.00
- The sender pays the amount plus the fee

Work in progress. Setup and usage instructions will be added as the project is built.

## Run it

1. Copy `.env.example` to `.env` and fill it in ([docs/environment.md](docs/environment.md)).
2. `docker compose up --build` (add `--profile local-db` to use a local PostgreSQL container).
3. `curl http://localhost:8000/health` returns `{"status":"ok"}` once the API and database are up.
