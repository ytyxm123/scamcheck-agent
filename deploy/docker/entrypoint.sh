#!/bin/sh
set -eu
umask 027

mkdir -p /data/credentials /data/cache /app/media /app/knowledge /app/staticfiles

if [ "${1:-}" = "gunicorn" ]; then
    python -c 'import os; key = os.getenv("DJANGO_SECRET_KEY", ""); production = os.getenv("DJANGO_DEBUG", "false").lower() != "true"; assert not production or (len(key) >= 32 and not key.startswith(("replace-", "django-insecure"))), "Set a private random DJANGO_SECRET_KEY before production startup"'
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput
fi

exec "$@"
