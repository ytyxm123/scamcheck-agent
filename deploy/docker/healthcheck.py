"""Check Django HTTP readiness without a login or a model/API request."""
from http.client import HTTPConnection
import os

allowed = os.getenv('DJANGO_ALLOWED_HOSTS', 'localhost').split(',')[0].strip()
host = allowed.lstrip('.') if allowed and allowed != '*' else 'localhost'
connection = HTTPConnection('127.0.0.1', 8000, timeout=3)
try:
    connection.request('GET', '/api/user/getInfo/', headers={
        'Host': host,
        'X-Forwarded-Proto': 'https',
    })
    response = connection.getresponse()
    # This endpoint normally rejects anonymous users; that proves Django,
    # routing and authentication middleware are serving HTTP successfully.
    if response.status not in {200, 401, 403}:
        raise SystemExit(f'Django healthcheck failed: HTTP {response.status}')
finally:
    connection.close()
