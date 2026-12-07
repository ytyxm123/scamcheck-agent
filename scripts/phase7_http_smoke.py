"""TCP smoke against the running local demo, private credentials never exported."""
import json,re,time,sqlite3,uuid
from pathlib import Path
from datetime import datetime,timezone
import requests
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'benchmarks/phase7_v1/raw_runs'/('http-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));OUT.mkdir(parents=True,exist_ok=False)
def login(filename):
    raw=(ROOT/'.run'/filename).read_text(encoding='utf-8-sig')
    fields=dict(re.findall(r'^(Username|Password):\s*(.+)$',raw,re.M))
    session=requests.Session();response=session.post('http://127.0.0.1:8006/api/user/login/',json={'username':fields['Username'],'password':fields['Password']},timeout=15)
    payload=response.json()
    if payload.get('result')!='success':raise RuntimeError('Local sign-in failed')
    session.headers['Authorization']='Bearer '+payload['access'];return session
def main():
    deadline=time.monotonic()+60
    while True:
        try:
            requests.get('http://127.0.0.1:8006/api/scamcheck/cases/',timeout=2)
            break
        except requests.ConnectionError:
            if time.monotonic()>=deadline:raise
            time.sleep(.5)
    client=login('demo-credentials.txt');base='http://127.0.0.1:8006/api/scamcheck/'
    checks={'frontend_status':requests.get('http://127.0.0.1:5176/investigations/',timeout=15).status_code,'login_ok':True,
        'case_list_status':client.get(base+'cases/',timeout=15).status_code,'ordinary_trace_admin_status':client.get('http://127.0.0.1:8006/api/observability/traces/',timeout=15).status_code}
    case=client.post(base+'cases/',json={'title':'第七阶段 HTTP 验收（合成材料）'},timeout=15).json();cid=case['case_id']
    uploaded=client.post(base+f'cases/{cid}/artifacts/',files={'file':('notice.txt','测试招聘材料：要求先交培训费3000元。'.encode(),'text/plain')},timeout=15)
    checks['upload_status']=uploaded.status_code
    def wait(jid):
        deadline=time.monotonic()+240
        while time.monotonic()<deadline:
            job=client.get(base+f'jobs/{jid}/',timeout=15).json()
            if job['status'] in ['completed','failed']:return job
            time.sleep(.5)
        raise TimeoutError('Smoke worker timeout')
    parse=wait(uploaded.json()['job']['job_id'])
    submitted=client.post(base+f'cases/{cid}/messages/',json={'content':'请核验所上传的招聘要求，保留证据出处。'},timeout=15)
    job=wait(submitted.json()['job_id']);snapshot=client.get(base+f'cases/{cid}/',timeout=15).json()
    checks.update(parse_job_status=parse['status'],investigation_status=job['status'],report_present=bool(snapshot['reports']))
    admin=login('admin-credentials.txt');traces=[]
    with sqlite3.connect(ROOT/'backend/db.sqlite3') as db:
        for jid in [parse['job_id'],job['job_id']]:
            tid=db.execute('SELECT trace_id FROM web_investigationjob WHERE id=?',(uuid.UUID(jid).hex,)).fetchone()[0]
            response=admin.get(f'http://127.0.0.1:8006/api/observability/traces/{uuid.UUID(tid)}/',timeout=15)
            traces.append({'trace_id':str(uuid.UUID(tid)),'admin_http':response.status_code,'detail':response.json()})
    names=[s['name'] for t in traces for s in t['detail'].get('spans',[])]
    checks['upload_validation_span']='artifact_validation' in names;checks['request_received_span']='request_received' in names
    result={'case_id':cid,'synthetic':True,'mocked':False,'tcp_http':True,'checks':checks,'snapshot':snapshot,'traces':traces}
    (OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'checks':checks,'record':str(OUT/'result.json')},ensure_ascii=False))
if __name__=='__main__':main()
