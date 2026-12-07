"""Actual integration probes; not a public fraud benchmark score."""
import argparse
from pathlib import Path
import os
import sys
import json
import hashlib
import time
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','backend.settings')
import django
django.setup()
from django.contrib.auth.models import User
from web.models.scamcheck import InvestigationCase,Evidence,Artifact,InvestigationJob
from web.scamcheck.files import controlled_path
from web.scamcheck import mcp_bridge
from web.scamcheck.parsing import parse_artifact
from web.scamcheck.agent import Investigation


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--live-model',action='store_true');args=parser.parse_args()
    directory=ROOT/'.run/integration'/('run-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    directory.mkdir(parents=True,exist_ok=False)
    owner=User.objects.get(username='demo')
    case=InvestigationCase.objects.create(owner=owner,title='本机集成验证（人工构造材料）')
    Evidence.objects.create(case=case,evidence_type='user_statement',content='测试招聘材料，域名 https://example.org。对方要求先交培训费3000元。',extraction_method='synthetic_test')
    result={'case_id':str(case.id),'source':'author-constructed regression materials, not real scam records',
            'file_parsers':{},'mcp':{},'model_experiment_run':False}
    for name in ['recruitment.png','recruitment.pdf','recruitment.docx','qr.png']:
        path=ROOT/'.run/fixtures'/name
        if not path.exists():continue
        a=Artifact.objects.create(case=case,artifact_type='image' if path.suffix=='.png' else 'document',
            original_filename=name,mime_type='image/png' if path.suffix=='.png' else 'application/pdf' if path.suffix=='.pdf' else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            file_hash=hashlib.sha256(path.read_bytes()).hexdigest())
        a.storage_name=f'{case.id}/{a.id}{path.suffix}'
        out=controlled_path(a.storage_name);out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(path.read_bytes());a.save()
        if name=='qr.png':qr_artifact=a;continue
        started=time.monotonic()
        try:
            parsed=parse_artifact(a);a.refresh_from_db()
            result['file_parsers'][name]={**parsed,'status':'completed','text':a.extracted_text,
                'mcp_fallback':a.structured_content.get('ocr_mcp_fallback_error'),
                'source_locations':list(a.segments.values('page_number','bounding_box','extraction_confidence')),
                'elapsed_seconds':round(time.monotonic()-started,3)}
        except Exception as exc:result['file_parsers'][name]={'status':'failed','error':type(exc).__name__}
        (directory/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    domains=['example.org']
    result['discovered_tools']=mcp_bridge.discover(case,domains)
    for name,arguments in [('domain_similarity_check',{'domain':'example.org','claimed_brand':'Example'}),
                           ('dns_lookup',{'domain':'example.org'}),('tls_certificate_inspect',{'domain':'example.org'}),
                           ('rdap_lookup',{'domain':'example.org'}),('qr_payload_decode',{'artifact_id':str(qr_artifact.id)})]:
        result['mcp'][name]=mcp_bridge.call(case,domains,name,arguments)
        print(name,result['mcp'][name]['status'],flush=True)
        (directory/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    if args.live_model:
        job=InvestigationJob.objects.create(case=case,status='processing')
        report=Investigation(job).run()
        result['model_experiment_run']=True;result['agent_result']=report;result['trace_id']=str(job.trace_id)
        result['case_state_recovered_from_db']=InvestigationCase.objects.get(id=case.id).state
        job.status='completed';job.result=report;job.save(update_fields=['status','result','updated_at'])
    (directory/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'case_id':str(case.id),'file_statuses':{k:v['status'] for k,v in result['file_parsers'].items()},'tools':len(result['discovered_tools']),'record':str(directory/'result.json')}))


if __name__=='__main__':main()
