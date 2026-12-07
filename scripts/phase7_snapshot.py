"""Immutable pre-change manifest, no secrets or user files copied."""
from pathlib import Path
import hashlib, json
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'benchmarks/phase7_v1/before'
OUT.mkdir(parents=True,exist_ok=True)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
files={str(p.relative_to(ROOT)).replace('\\','/'):digest(p) for folder in ['backend/web/scamcheck','backend/document_processing','backend/mcp_servers/scamcheck_security'] for p in (ROOT/folder).rglob('*.py')}
for name in ['backend/web/models/scamcheck.py','backend/web/models/observability.py','backend/web/observability/recorder.py','backend/web/management/commands/scamcheck_worker.py','backend/web/test_scamcheck.py']:
    files[name]=digest(ROOT/name)
historical={str(p.relative_to(ROOT)).replace('\\','/'):digest(p) for p in (ROOT/'.run/integration').rglob('*.json')}
baseline=json.loads((ROOT/'docs/source-baseline.json').read_text(encoding='utf8'))
original=Path(r'D:\jobs\LLM\AIFriends')
unchanged=[name for name,hash_ in baseline.items() if (original/name).is_file() and digest(original/name)==hash_]
record={'created_at':datetime.now(timezone.utc).isoformat(),'production_hashes':files,'historical_hashes':historical,'original_files':len(baseline),'original_unchanged':len(unchanged)}
path=OUT/'manifest.json'
with path.open('x',encoding='utf8') as f:json.dump(record,f,ensure_ascii=False,indent=2)
print(json.dumps({'manifest':str(path),'original_unchanged':len(unchanged),'historical_records':len(historical)}))
