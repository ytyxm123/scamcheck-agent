"""Read-only export of isolated synthetic acceptance data, excluding auth/secrets."""
import argparse,json,sqlite3
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--runtime',required=True);args=parser.parse_args()
db=(ROOT/'.run/phase7'/args.runtime/'acceptance.sqlite3').resolve()
if not db.is_relative_to((ROOT/'.run/phase7').resolve()):raise ValueError('Runtime outside acceptance directory')
tables=['web_investigationcase','web_casemessage','web_artifact','web_extractedsegment','web_evidence','web_riskreport','web_investigationjob','web_casememoryrevision','web_toolinvocation','web_trace','web_span']
result={'runtime':args.runtime,'tables':{}}
with sqlite3.connect('file:'+db.as_posix()+'?mode=ro',uri=True) as conn:
    conn.row_factory=sqlite3.Row
    for table in tables:
        rows=[]
        for record in conn.execute('SELECT * FROM '+table):
            row=dict(record)
            for key,value in row.items():
                if isinstance(value,str) and value[:1] in ['{','[']:
                    try:row[key]=json.loads(value)
                    except ValueError:pass
            rows.append(row)
        result['tables'][table]=rows
out=ROOT/'benchmarks/phase7_v1/exports'/args.runtime;out.mkdir(parents=True,exist_ok=True)
path=out/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
with path.open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
print('Read-only exported',args.runtime)
