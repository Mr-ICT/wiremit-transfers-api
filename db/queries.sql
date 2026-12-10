-- (a) PENDING transfers older than 1 hour, with names (oldest first = most urgent)
SELECT t.id, c.full_name AS customer, r.full_name AS recipient,
       t.amount, t.fee, t.total, t.created_at,
       now() - t.created_at AS pending_for
FROM transfers t
JOIN customers  c ON c.id = t.customer_id
JOIN recipients r ON r.id = t.recipient_id
WHERE t.status = 'PENDING'
  AND t.created_at < now() - interval '1 hour'
ORDER BY t.created_at;

-- (b) Total amount and fees per customer this month, highest first
SELECT c.id, c.full_name,
       count(*)      AS transfers,
       sum(t.amount) AS total_amount,
       sum(t.fee)    AS total_fees
FROM customers c
JOIN transfers t ON t.customer_id = c.id
WHERE t.created_at >= date_trunc('month', now())
  AND t.created_at <  date_trunc('month', now()) + interval '1 month'
  AND t.status IN ('PENDING', 'PAID')
GROUP BY c.id, c.full_name
ORDER BY total_amount DESC;

-- (c) Customers who have never sent a transfer
SELECT c.id, c.full_name, c.email
FROM customers c
WHERE NOT EXISTS (SELECT 1 FROM transfers t WHERE t.customer_id = c.id)
ORDER BY c.full_name;

-- (d) Money is conserved: all balances = all welcome credits, and each wallet = its entries
SELECT
  (SELECT sum(balance) FROM wallets)
    = (SELECT sum(amount) FROM wallet_entries WHERE entry_type = 'WELCOME_CREDIT') AS totals_match,
  NOT EXISTS (
    SELECT 1 FROM wallets w
    WHERE w.balance <> (SELECT coalesce(sum(e.amount), 0) FROM wallet_entries e WHERE e.wallet_id = w.id)
  ) AS every_wallet_matches_its_ledger;
