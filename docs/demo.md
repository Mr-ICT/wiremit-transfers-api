# Demo script

A 10-minute walkthrough from a clean machine.

## Prerequisites

- Docker and Docker Compose
- `.env` file with `DATABASE_URL`, `JWT_SECRET` and `APP_ENV` (see [environment.md](environment.md))

## Setup

```bash
docker compose down -v
docker compose up --build
```

Wait for `migrate` to finish and `api` + `worker` to start. Open http://localhost:8000/health.

## Seeded customers

All use password `Demo-Pass-2026!` and start with 2,500.00 USD.

| Name | Email |
| --- | --- |
| Chipo Moyo | chipo@demo.wiremit.test |
| Tendai Ncube | tendai@demo.wiremit.test |
| Rudo Dube | rudo@demo.wiremit.test |
| Farai Sibanda | farai@demo.wiremit.test |

## The script

| Min | Step | How | Proves |
| --- | --- | --- | --- |
| 0–1 | Start from scratch | `docker compose down -v && docker compose up --build` | One-command start; migrations and seed ran |
| 1–2 | Log in as Chipo | `POST /auth/login` | Auth, balance, monthly summary |
| 2–3 | Send 100.00 to Tendai | `POST /transfers` with Idempotency-Key | 201; balance drops 103.00; status PENDING |
| 3–4 | Invalid transfer | Send amount 9.99 | 400 VALIDATION_FAILED with field errors |
| 4–5 | Cancel | Send 40.00, then `PATCH /transfers/{id}/cancel`; cancel again | 200 + refund; then 409 TRANSFER_NOT_CANCELLABLE |
| 5–6 | Money arrives | Watch worker log; check Tendai's balance | PENDING → PAID; Tendai's balance up 100.00 |
| 6–7 | Failure on purpose | Send 50.13 | FAILED after delay; 52.13 refunded |
| 7–8 | Double submit | `docker compose exec api python -m app.cli demo idempotency` | Same key twice → one transfer, second REPLAYED |
| 8–9 | Overdraft race | `docker compose exec api python -m app.cli demo race` | Two parallel 1,000.00 sends: one 201, one 409 |
| 9–10 | Queries | `docker compose exec api python -m app.cli seed-ledger` | Conservation check passes |

## Demo CLI commands

```bash
# Idempotency: sends the same transfer twice with one key
docker compose exec api python -m app.cli demo idempotency

# Race condition: two parallel sends from an almost-empty wallet
docker compose exec api python -m app.cli demo race

# Conservation check
docker compose exec api python -m app.cli seed-ledger

# Rebuild monthly summaries from transfer history
docker compose exec api python -m app.cli rebuild-summaries
```

## VS Code REST Client

Open `scripts/demo.http` and run requests in order. The login response captures the token for
subsequent requests.
