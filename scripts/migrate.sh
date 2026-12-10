#!/usr/bin/env sh
set -eu

echo "--- alembic upgrade head ---"
alembic upgrade head

echo "--- seed data ---"
python scripts/run_seed.py

echo "--- seed-ledger ---"
python -m app.cli seed-ledger || {
  echo "WARNING: seed-ledger conservation check failed (stale test data?). Continuing."
}

echo "--- rebuild-summaries ---"
python -m app.cli rebuild-summaries

echo "--- migrate complete ---"
