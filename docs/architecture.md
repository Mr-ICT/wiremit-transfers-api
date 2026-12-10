# Architecture

A modular monolith: one FastAPI service, one PostgreSQL database, one settlement worker.

## System overview

```mermaid
flowchart LR
  Client["Client<br/>(web UI, curl, /docs)"] --> API
  subgraph API["API (FastAPI)"]
    Auth["Auth middleware<br/>JWT HS256"] --> Controllers
    Controllers --> Services["Services + domain rules"]
    Services --> Repos["Repositories<br/>SQLAlchemy 2.0 async"]
  end
  subgraph PG["PostgreSQL"]
    customers
    wallets["wallets + wallet_entries"]
    transfers["transfers + transfer_events"]
    outbox
    processed_events
    summaries["customer_monthly_summaries"]
  end
  Repos -->|writes| transfers
  Repos -->|reads| summaries
  Worker["Settlement worker<br/>polls every 2s"] -->|settles, credits wallets,<br/>updates summaries| PG
```

## Modules

| Module | Owns | Depends on |
| --- | --- | --- |
| `auth` | `credentials`, `revoked_tokens` | `customers`, `wallets` |
| `customers` | `customers`, `recipients` | — |
| `wallets` | `wallets`, `wallet_entries` | — |
| `transfers` | `transfers`, `transfer_events`, `outbox` | `customers`, `wallets` |
| `reporting` | `customer_monthly_summaries`, `processed_events` | — (reads outbox events) |
| `shared` | common code (kernel, db, web) | no feature module |

Modules import each other only through `api.py`. The domain layer is pure Python: no FastAPI,
Pydantic or SQLAlchemy.

## Layers (inside each module)

```
presentation/controllers   thin FastAPI routes
presentation/dto           Pydantic request/response models
service                    use cases, @transactional
domain                     dataclasses, rules, errors, ports (Protocol)
persistence                SQLAlchemy models, repository implementations
internal                   helpers used only inside the module
dependencies.py            Depends() wiring
api.py                     public interface for other modules
```

## Key patterns

### Write path: outbox + atomic transfer

`POST /transfers` writes the transfer, its first event, an outbox row and the wallet hold in one
database transaction. No half-saved transfers, no background tasks in the request path.

### Settlement worker

The worker polls `outbox` with `SELECT ... FOR UPDATE SKIP LOCKED`, settles PENDING transfers older
than `SETTLEMENT_DELAY_SECONDS` (default 60), and writes wallet entries in its own transaction:

- **PAID**: credits the amount to the recipient's wallet and the fee to the fees wallet.
- **FAILED**: refunds the total to the sender's wallet.

The simulated payment provider fails amounts ending in `.13`.

### Exactly-once effects

Each consumer (`settlement`, `reporting`) records `(consumer, event_id)` in `processed_events` in
the same transaction as its effect. A crash rolls everything back; a redelivered event hits the
primary key and is skipped.

### Wallet holds

Balance is debited with a conditional UPDATE:

```sql
UPDATE wallets SET balance = balance - :total
WHERE customer_id = :id AND balance >= :total
RETURNING balance
```

No row back means `INSUFFICIENT_FUNDS`. Two concurrent sends from the same wallet: one wins, one
gets 409. The balance can never go negative.

### Summary read model

The reporting projector processes `transfer.created`, `transfer.cancelled` and `transfer.failed`
events, upserting into `customer_monthly_summaries`. `GET /customers/{id}/summary` reads only that
table — no on-the-fly aggregation.

### Response envelope

Every endpoint (except `/health`) returns the same JSON shape: `error`, `status`, `code`, `message`,
`data`, `errors`, `meta`, and optionally `pagination`. See [api-contract.md](api-contract.md).

## Entry points

| File | Role |
| --- | --- |
| `app/main.py` | API composition root (FastAPI app factory) |
| `app/worker.py` | Settlement worker + summary projector |
| `app/cli.py` | CLI: `seed-ledger`, `rebuild-summaries`, `export-openapi`, `demo` commands |
