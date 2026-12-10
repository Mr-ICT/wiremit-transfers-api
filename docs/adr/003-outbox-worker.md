# ADR 003: Outbox pattern for async settlement

## Status

Accepted

## Context

Settlement (moving a transfer from PENDING to PAID or FAILED) must happen asynchronously, after a
configurable delay, without losing events if the process crashes.

## Decision

Use the transactional outbox pattern:

1. `POST /transfers` writes the transfer, its first event, and an outbox row in one transaction.
2. The worker polls unprocessed outbox rows with `SELECT ... FOR UPDATE SKIP LOCKED`.
3. Each event is processed exactly once: `processed_events` records `(consumer, event_id)` in the
   same transaction as the effect. A crash rolls both back; a redelivery hits the primary key.

## Consequences

- No messages are lost: the outbox row is committed with the transfer.
- The worker is simple: a polling loop with no external message broker.
- `SKIP LOCKED` allows multiple workers without double-processing.
- Trade-off: polling adds a small delay (2 seconds) on top of the settlement delay. Acceptable for
  an MVP; a `LISTEN/NOTIFY` or external queue could reduce it later.
