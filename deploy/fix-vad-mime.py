"""Correct VAD MIME types without overwriting Certbot's HTTPS configuration."""
from datetime import datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def main():
    if os.geteuid() != 0:
        raise SystemExit('Run with sudo and the application Python interpreter.')
    configuration = Path('/etc/nginx/sites-available/aifriends')
    original = configuration.read_text(encoding='utf-8')
    replacement = '''location /vad/ {
        types {
            application/javascript js mjs;
            application/wasm wasm;
            application/octet-stream onnx;
        }
        try_files $uri =404;
    }'''
    pattern = r'location\s+/vad/\s*\{\s*try_files\s+\$uri\s+=404;\s*\}'
    updated, matches = re.subn(pattern, lambda _: replacement, original)
    if matches == 0 and replacement in original:
        print('VAD MIME configuration is already correct.')
        return
    if matches != 1:
        raise SystemExit('Unexpected VAD configuration; no files changed. Ask for a configuration review.')
    if not subprocess.run(['nginx', '-t']).returncode == 0:
        raise SystemExit('Existing Nginx configuration is invalid; no files changed.')
    backup = configuration.with_name('aifriends.before-vad-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    shutil.copy2(configuration, backup)
    try:
        configuration.write_text(updated, encoding='utf-8')
        subprocess.run(['nginx', '-t'], check=True)
        subprocess.run(['systemctl', 'reload', 'nginx'], check=True)
    except Exception:
        shutil.copy2(backup, configuration)
        subprocess.run(['nginx', '-t'], check=True)
        subprocess.run(['systemctl', 'reload', 'nginx'], check=True)
        raise
    print('VAD MIME types fixed. HTTPS settings unchanged. Backup:', backup)


if __name__ == '__main__':
    main()
