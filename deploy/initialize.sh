#!/usr/bin/env bash
# Run as the application owner after dependencies are installed.
set -euo pipefail
APP_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_ROOT/backend"
PYTHON="$APP_ROOT/.venv/bin/python"
"$PYTHON" -c 'import django, gunicorn, langgraph, lancedb'
"$PYTHON" manage.py migrate --noinput
"$PYTHON" manage.py collectstatic --noinput
"$PYTHON" manage.py bootstrap_admin --username admin
"$PYTHON" manage.py bootstrap_admin --username yxm --regular-user
echo 'Database and accounts are ready. Account passwords were not printed.'
