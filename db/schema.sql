-- customers module
CREATE TABLE customers (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  full_name   TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
  email       TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX customers_email_lower_idx ON customers (lower(email));

CREATE TABLE recipients (            -- a sender's saved recipient = another registered customer
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  customer_id            UUID NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,  -- owner (sender)
  recipient_customer_id  UUID NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,  -- who receives
  full_name              TEXT NOT NULL,                                               -- display snapshot
  created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (customer_id <> recipient_customer_id),
  UNIQUE (customer_id, recipient_customer_id),
  UNIQUE (id, customer_id)             -- target of the composite FK on transfers
);
CREATE INDEX recipients_recipient_customer_idx ON recipients (recipient_customer_id);

-- auth module
CREATE TABLE credentials (
  customer_id    UUID PRIMARY KEY REFERENCES customers(id) ON DELETE RESTRICT,
  password_hash  TEXT NOT NULL,       -- Argon2id, never the password
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE revoked_tokens (         -- logout deny-list
  jti          UUID PRIMARY KEY,
  customer_id  UUID NOT NULL REFERENCES customers(id),
  expires_at   TIMESTAMPTZ NOT NULL
);

-- transfers module
CREATE TABLE transfers (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  customer_id      UUID NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
  recipient_id     UUID NOT NULL,
  amount           NUMERIC(12,2) NOT NULL CHECK (amount BETWEEN 10 AND 1000),
  fee              NUMERIC(12,2) NOT NULL CHECK (fee >= 2.00),
  total            NUMERIC(12,2) NOT NULL,
  currency         CHAR(3) NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
  status           TEXT NOT NULL DEFAULT 'PENDING'
                   CHECK (status IN ('PENDING','PAID','FAILED','CANCELLED')),
  idempotency_key  TEXT NOT NULL,
  request_hash     TEXT NOT NULL,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (total = amount + fee),
  FOREIGN KEY (recipient_id, customer_id)
    REFERENCES recipients(id, customer_id) ON DELETE RESTRICT,
  CONSTRAINT uq_transfers_customer_idempotency UNIQUE (customer_id, idempotency_key)
);
CREATE INDEX transfers_customer_created_idx
  ON transfers (customer_id, created_at DESC, id DESC);
CREATE INDEX transfers_recipient_created_idx
  ON transfers (recipient_id, created_at DESC, id DESC);
CREATE INDEX transfers_pending_created_idx
  ON transfers (created_at) WHERE status = 'PENDING';

CREATE TABLE transfer_events (        -- child of transfers, append-only
  id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  transfer_id  UUID NOT NULL REFERENCES transfers(id) ON DELETE RESTRICT,
  from_status  TEXT,
  to_status    TEXT NOT NULL,
  reason       TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX transfer_events_transfer_idx ON transfer_events (transfer_id, id);

CREATE TABLE outbox (
  id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  event_type    TEXT NOT NULL CHECK (event_type IN
                  ('transfer.created','transfer.cancelled','transfer.paid','transfer.failed')),
  transfer_id   UUID NOT NULL REFERENCES transfers(id),
  payload       JSONB NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  request_id    TEXT                  -- links the event to the API log line
);
CREATE INDEX outbox_type_idx ON outbox (event_type, id);   -- consumers track progress in processed_events

-- wallets module
CREATE TABLE wallets (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  customer_id  UUID UNIQUE REFERENCES customers(id),           -- NULL only for the fees wallet
  kind         TEXT NOT NULL CHECK (kind IN ('CUSTOMER','FEES')),
  currency     CHAR(3) NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
  balance      NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (balance >= 0),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK ((kind = 'CUSTOMER') = (customer_id IS NOT NULL))
);
CREATE UNIQUE INDEX wallets_single_fees_wallet ON wallets (kind) WHERE kind = 'FEES';

CREATE TABLE wallet_entries (         -- append-only ledger
  id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  wallet_id      UUID NOT NULL REFERENCES wallets(id),
  transfer_id    UUID REFERENCES transfers(id),
  entry_type     TEXT NOT NULL CHECK (entry_type IN
                   ('WELCOME_CREDIT','TRANSFER_HOLD','TRANSFER_REFUND','TRANSFER_CREDIT','FEE_INCOME')),
  amount         NUMERIC(14,2) NOT NULL CHECK (amount <> 0),   -- signed: negative = money out
  balance_after  NUMERIC(14,2) NOT NULL CHECK (balance_after >= 0),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK ((entry_type = 'WELCOME_CREDIT') = (transfer_id IS NULL)),
  UNIQUE (wallet_id, transfer_id, entry_type)                   -- each posting at most once
);
CREATE UNIQUE INDEX wallet_entries_one_welcome ON wallet_entries (wallet_id)
  WHERE entry_type = 'WELCOME_CREDIT';
CREATE INDEX wallet_entries_statement_idx ON wallet_entries (wallet_id, id DESC);

-- shared: event consumption (one row per consumer per event)
CREATE TABLE processed_events (
  consumer      TEXT NOT NULL CHECK (consumer IN ('settlement','reporting')),
  event_id      BIGINT NOT NULL REFERENCES outbox(id),
  processed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (consumer, event_id)     -- each consumer handles each event at most once
);

-- reporting module (read model)

CREATE TABLE customer_monthly_summaries (
  customer_id     UUID NOT NULL REFERENCES customers(id),
  month           DATE NOT NULL CHECK (month = date_trunc('month', month)),
  transfer_count  INTEGER NOT NULL DEFAULT 0 CHECK (transfer_count >= 0),
  total_amount    NUMERIC(14,2) NOT NULL DEFAULT 0,
  total_fees      NUMERIC(14,2) NOT NULL DEFAULT 0,
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (customer_id, month)
);
