"""Check files eligible for publication; never print detected secret values.

This is a lightweight guard, not a full security audit or Git-history scan.
"""
from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
names = subprocess.check_output(['git', '-C', str(root), 'ls-files', '--cached', '--others',
                                  '--exclude-standard', '-z']).decode('utf-8').split('\0')
violations = []
for name in sorted(set(filter(None, names))):
    path = root / name
    if not path.is_file():
        continue
    parts = set(Path(name).parts)
    private = (path.name == '.env' or (path.name.startswith('.env.') and path.name != '.env.example')
               or bool(parts & {'media', 'node_modules', '.venv', 'lancedb_storage', 'backups'})
               or path.suffix in {'.sqlite3', '.db', '.bak', '.log'}
               or name == 'backend/web/documents/data.txt'
               or path.name in {'admin-credentials.txt', 'demo-credentials.txt'})
    if private:
        violations.append(f'Private/generated file: {name}')
        continue
    if path.suffix in {'.py', '.js', '.ts', '.vue', '.md', '.txt', '.json', '.example', '.sh', '.ps1'}:
        data = path.read_bytes()
        if re.search(rb'\bsk-[A-Za-z0-9_.-]{24,}', data):
            violations.append(f'Possible API credential: {name} (value hidden)')
if violations:
    print('\n'.join(violations))
    sys.exit(1)
print('Publishable file check passed. Private/generated files and recognized API-key patterns were not found.')
print('This does not certify Git history or all possible secret formats.')
