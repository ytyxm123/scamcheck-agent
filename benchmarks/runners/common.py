"""Append-only experiments and individually rerunnable outputs."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,uuid,subprocess,sys,platform
ROOT=Path(__file__).resolve().parents[1]
def now():return datetime.now(timezone.utc).isoformat()
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2,default=str)
class Experiment:
    def __init__(self,name,config):
        self.id=name+'-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+uuid.uuid4().hex[:8]
        self.path=ROOT/'phase8_runs'/self.id
        project=ROOT.parent
        sources={str(p.relative_to(project)).replace('\\','/'):sha(p) for folder in ['benchmarks/adapters','benchmarks/runners','benchmarks/metrics','backend/web/scamcheck','backend/document_processing'] for p in (project/folder).rglob('*.py')}
        dump(self.path/'config.json',{'experiment_id':self.id,'started_at':now(),'python':sys.version,'platform':platform.platform(),'code_hashes':sources,
            'git_head':subprocess.run(['git','rev-parse','HEAD'],cwd=project,capture_output=True,text=True).stdout.strip() or 'uncommitted_repository',**config})
    def output(self,sample_id,result):
        record={'experiment_id':self.id,'output_id':str(uuid.uuid4()),'sample_id':sample_id,'recorded_at':now(),**result}
        dump(self.path/'outputs'/(record['output_id']+'.json'),record);return record
    def finish(self,summary):dump(self.path/'summary.json',{'experiment_id':self.id,'ended_at':now(),**summary})
