"""Read approved model settings from SSH stdin and create a private server env.

No credentials are printed. Existing environments are never overwritten.
"""
import json
import os
from pathlib import Path
import secrets
import sys


root = Path('/home/acs/AIFriends')
destination = root / 'backend/.env'
allowed = {
    'API_KEY', 'API_BASE', 'CHAT_MODEL', 'MEMORY_MODEL', 'MEMORY_API_KEY',
    'MEMORY_API_BASE', 'MEMORY_EMBEDDING_MODEL', 'MEMORY_EMBEDDING_DIMENSIONS',
    'MEMORY_EMBEDDING_API_KEY', 'MEMORY_EMBEDDING_API_BASE', 'MEMORY_USE_EMBEDDINGS',
    'WSS_URL', 'VOICE_URL', 'TTS_MODEL',
}
incoming = json.load(sys.stdin)
values = {key: str(value) for key, value in incoming.items() if key in allowed and value}
if not values.get('API_KEY'):
    raise SystemExit('No API_KEY supplied; environment was not created.')
values.update({
    'DJANGO_DEBUG': 'false',
    'DJANGO_SECRET_KEY': secrets.token_urlsafe(64),
    'DJANGO_ALLOWED_HOSTS': 'app8156.acapp.acwing.com.cn,127.0.0.1,localhost',
    'DJANGO_TRUST_PROXY': 'true',
    'DJANGO_CSRF_TRUSTED_ORIGINS': 'https://app8156.acapp.acwing.com.cn',
    'DJANGO_MEDIA_ROOT': '/var/www/aifriends/media',
    'DJANGO_MEDIA_URL': '/media/',
    'CORS_ALLOWED_ORIGINS': 'https://app8156.acapp.acwing.com.cn',
    'ALLOW_REGISTRATION': 'false',
    # No local voice or account data is copied to the new server.
    'ENABLE_TTS': 'true',
    'TTS_MODEL': values.get('TTS_MODEL', 'cosyvoice-v3-flash'),
    'KNOWLEDGE_SOURCE_PATH': './web/documents/data.txt',
    'KNOWLEDGE_TABLE_NAME': 'my_knowledge_base',
})
descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
    for key, value in values.items():
        handle.write(f'{key}={json.dumps(value, ensure_ascii=False)}\n')
print('Private production environment created (0600). No local user data copied.')
