# ADR 002: Wallet holds with conditional UPDATE

## Status

Accepted

## Context

When a customer creates a transfer, the total (amount + fee) must be debited from their wallet. Two
concurrent transfers from the same wallet must not overdraw it.

## Decision

Use a single conditional UPDATE:

```sql
UPDATE wallets SET balance = balance - :total
WHERE customer_id = :id AND balance >= :total
RETURNING balance
```

If no row is returned, the balance is too low and the whole transaction rolls back. This is atomic at
the database level — no application-level locking or read-then-write.

## Consequences

- The balance can never go negative.
- Two concurrent sends: one wins, one gets `409 INSUFFICIENT_FUNDS`. Proven by the `demo race` CLI.
- No row-level locks held between reads and writes — better throughput under contention.
- A full double-entry ledger (debit/credit pairs) would be a stronger audit trail; the current
  `wallet_entries` append-only log is a step in that direction.
