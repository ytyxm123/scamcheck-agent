"""Isolated acceptance database/files; never points at the interactive demo DB."""
from .settings import *

SCAMCHECK_PRIVATE_ROOT = Path(os.environ['SCAMCHECK_PHASE7_ROOT']) / 'private'
DATABASES['default']['NAME'] = Path(os.environ['SCAMCHECK_PHASE7_ROOT']) / 'acceptance.sqlite3'
ALLOWED_HOSTS = ['testserver', '127.0.0.1', 'localhost']
