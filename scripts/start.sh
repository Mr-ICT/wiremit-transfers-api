#!/usr/bin/env sh
set -eu

echo "--- running migrations ---"
sh scripts/migrate.sh

echo "--- starting api ---"
exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log --no-server-header
