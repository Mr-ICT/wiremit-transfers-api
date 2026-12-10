#!/usr/bin/env sh
set -eu

echo "--- alembic upgrade head ---"
alembic upgrade head

echo "--- seed data ---"
python scripts/run_seed.py

# Future steps (added as the CLI commands are built):
# echo "--- seed-ledger ---"
# python -m app.cli seed-ledger
#
# echo "--- rebuild-summaries ---"
# python -m app.cli rebuild-summaries

echo "--- migrate complete ---"
