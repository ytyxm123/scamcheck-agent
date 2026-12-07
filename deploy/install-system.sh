#!/usr/bin/env bash
# Run once with sudo after user-space setup and frontend build.
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
    echo 'Run with sudo bash /home/acs/AIFriends/deploy/install-system.sh'
    exit 1
fi
APP=/home/acs/AIFriends
test -x "$APP/.venv/bin/gunicorn"
test -f "$APP/backend/.env"
test -f "$APP/backend/static/frontend/index.html"
install -d -o acs -g www-data -m 0755 /var/www/aifriends
install -d -o acs -g www-data -m 0755 /var/www/aifriends/media
install -d -m 0755 /var/www/aifriends/acme
cp -a "$APP/backend/static/frontend" /var/www/aifriends/
install -d -m 0755 /var/www/aifriends/static
cp -a "$APP/backend/staticfiles/." /var/www/aifriends/static/
chmod -R a+rX /var/www/aifriends/frontend /var/www/aifriends/static
install -m 0644 "$APP/deploy/aifriends.service" /etc/systemd/system/aifriends.service
if [ ! -e /etc/nginx/sites-available/aifriends ]; then
    install -m 0644 "$APP/deploy/nginx-http.conf" /etc/nginx/sites-available/aifriends
fi
ln -sfn /etc/nginx/sites-available/aifriends /etc/nginx/sites-enabled/aifriends
nginx -t
systemctl daemon-reload
systemctl enable --now aifriends
systemctl reload nginx
echo 'AIFriends HTTP bootstrap ready. HTTPS must be configured before real login.'
