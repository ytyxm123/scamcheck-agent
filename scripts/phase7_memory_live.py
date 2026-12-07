"""Real screenshot + four additions/correction through authenticated API/worker."""
import os,sys,json,hashlib,secrets,subprocess,time
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'benchmarks/phase7_v1/raw_runs'/('memory-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));OUT.mkdir(parents=True,exist_ok=False)
RUNTIME=ROOT/'.run/phase7'/OUT.name;RUNTIME.mkdir(parents=True,exist_ok=False)
os.environ['DJANGO_SETTINGS_MODULE']='backend.phase7_settings';os.environ['SCAMCHECK_PHASE7_ROOT']=str(RUNTIME)
sys.path.insert(0,str(ROOT/'backend'))
import django
django.setup()
from django.core.management import call_command
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from django.core.files.uploadedfile import SimpleUploadedFile
from web.models.scamcheck import InvestigationCase
def save(name,data):(OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding='utf8')
def main():
    call_command('migrate',verbosity=0)
    user=User.objects.create_user(username='memory-live',password=secrets.token_urlsafe(24))
    client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer '+str(RefreshToken.for_user(user).access_token))
    case=client.post('/api/scamcheck/cases/',{'title':'多轮记忆真实API验收'},format='json').json();base=f'/api/scamcheck/cases/{case["case_id"]}/'
    # Existing author fixture (single line) is separately hashed, not a new real-world case.
    src=ROOT/'.run/fixtures/recruitment.png'
    save('source.json',{'source':'existing author-constructed regression fixture','synthetic':True,'license':'author test text/layout','sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'text':'测试招聘通知：入职前要求先交培训费3000元。'})
    turns=[]
    def wait(jid):
        with (OUT/(jid+'.worker.log')).open('w',encoding='utf8') as f:
            p=subprocess.run([sys.executable,'manage.py','scamcheck_worker','--once'],cwd=ROOT/'backend',env=os.environ.copy(),stdout=f,stderr=f,timeout=540)
        return {**client.get(f'/api/scamcheck/jobs/{jid}/').json(),'worker_exit':p.returncode}
    upload=client.post(base+'artifacts/',{'file':SimpleUploadedFile('memory.png',src.read_bytes(),content_type='image/png')}).json()
    save('upload.json',wait(upload['job']['job_id']))
    for i,text in enumerate(['请核验这张招聘截图。','公司：甲测试有限公司','报名网址：https://example.org','补充：要求先交培训费3000元。','更正：公司：乙测试有限公司'],1):
        payload={'content':text}
        if i==5:
            snapshot=client.get(base).json()
            payload['correction_evidence_ids']=[e['evidence_id'] for e in snapshot['evidence'] if e['active'] and '甲测试有限公司' in e['content']]
        r=client.post(base+'messages/',payload,format='json')
        if r.status_code!=202:raise RuntimeError('Message not accepted')
        jid=r.json()['job_id'];job=wait(jid);state=client.get(base).json()
        turns.append({'turn':i,'input':payload,'job':job,'snapshot':state});save('turns.json',turns)
        print('memory',i,job['status'],flush=True)
    dbcase=InvestigationCase.objects.get(pk=case['case_id'])
    from web.scamcheck.internal_tools import extract_entities,EmptyArgs
    entities=extract_entities(dbcase,EmptyArgs())
    event=client.post(f'/api/scamcheck/jobs/{jid}/events/');body=b''.join(event.streaming_content).decode()
    save('result.json',{'test_id':'MEM-LIVE-5','mocked':False,'case_id':case['case_id'],'turns':len(turns),
        'all_jobs_completed':all(x['job']['status']=='completed' for x in turns),'all_evidence_retained':len(turns[-1]['snapshot']['evidence'])>=len(turns[0]['snapshot']['evidence']),
        'current_entities':entities,'corrected_company_only':entities['companies']==['乙测试有限公司'],
        'old_company_inactive_history':dbcase.evidence.filter(content__contains='甲测试有限公司',active=False).exists(),
        'memory_history_count':dbcase.memory_revisions.count(),'sse_done':body.endswith('data: [DONE]\n\n'),'sse_content_type':event['Content-Type'],
        'execution_modes':[x['snapshot']['reports'][0]['content'].get('execution_mode') for x in turns]})
    print('RESULT',OUT,flush=True)
if __name__=='__main__':main()
