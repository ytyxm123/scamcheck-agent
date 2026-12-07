#!/usr/bin/env bash
set -euo pipefail
app=/home/acs/scamcheck-agent
mode=${1:-activate}
if [[ "$mode" != prepare && "$mode" != activate ]]; then echo 'Expected prepare or activate'; exit 2; fi
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup=/home/acs/scamcheck-backups/system-$stamp
install -d -o root -g root -m 0700 "$backup"
cp -a /etc/nginx/sites-available/aifriends "$backup/nginx-aifriends.conf"
systemctl cat aifriends > "$backup/aifriends.service.txt"
install -d -m 0755 /var/www/scamcheck/frontend /var/www/scamcheck/static /var/www/scamcheck/media
cp -a "$app/backend/static/frontend/." /var/www/scamcheck/frontend/
cp -a "$app/backend/staticfiles/." /var/www/scamcheck/static/
if [[ -d "$app/backend/media" ]]; then cp -a "$app/backend/media/." /var/www/scamcheck/media/; fi
chown -R root:root /var/www/scamcheck/frontend /var/www/scamcheck/static
find /var/www/scamcheck/frontend /var/www/scamcheck/static -type d -exec chmod 0755 {} +
find /var/www/scamcheck/frontend /var/www/scamcheck/static -type f -exec chmod 0644 {} +
chown -R acs:acs /var/www/scamcheck/media
install -m 0644 "$app/deploy/scamcheck-web.service" /etc/systemd/system/scamcheck-web.service
install -m 0644 "$app/deploy/scamcheck-worker.service" /etc/systemd/system/scamcheck-worker.service
systemctl daemon-reload
systemctl enable --now scamcheck-web.service scamcheck-worker.service
for attempt in {1..30}; do
  code=$(curl --max-time 3 -s -o /dev/null -w '%{http_code}' -H 'Host: app8156.acapp.acwing.com.cn' http://127.0.0.1:8006/api/scamcheck/cases/ || true)
  if [[ "$code" == 401 ]]; then break; fi
  sleep 1
done
# A 401 is expected without a JWT and proves routing/settings work.
code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: app8156.acapp.acwing.com.cn' http://127.0.0.1:8006/api/scamcheck/cases/)
if [[ "$code" != 401 ]]; then echo "Loopback acceptance failed: HTTP $code; site was not switched"; exit 1; fi
if [[ "$mode" == prepare ]]; then
  echo "SCAMCHECK_PREPARED backup=$backup; old public website retained"
  systemctl is-active scamcheck-web scamcheck-worker
  exit 0
fi
install -m 0644 "$app/deploy/scamcheck-nginx.conf" /etc/nginx/sites-available/aifriends
if ! nginx -t; then
  cp -a "$backup/nginx-aifriends.conf" /etc/nginx/sites-available/aifriends
  echo 'Nginx validation failed; previous configuration restored'
  exit 1
fi
systemctl reload nginx
echo "SCAMCHECK_DEPLOYED backup=$backup"
systemctl is-active scamcheck-web scamcheck-worker nginx
