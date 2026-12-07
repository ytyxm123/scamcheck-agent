"""Real local-worker/model check using only newly created synthetic demo chats."""
import json
from pathlib import Path
import re
import time
import uuid
from datetime import datetime, timezone

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.run/isolation-audit' / ('live-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
BASE = 'http://127.0.0.1:8006'


def main():
    OUT.mkdir(parents=True, exist_ok=False)
    credentials = dict(re.findall(r'^(Username|Password):\s*(.+)$',
        (ROOT / '.run/demo-credentials.txt').read_text(encoding='utf-8-sig'), re.M))
    session = requests.Session()
    response = session.post(BASE + '/api/user/login/', json={
        'username':credentials['Username'], 'password':credentials['Password']}, timeout=15)
    response.raise_for_status()
    session.headers['Authorization'] = 'Bearer ' + response.json()['access']
    created, records, checks = [], [], {}

    def create(label):
        r = session.post(BASE+'/api/scamcheck/cases/',json={'title':'隔离验收（合成）'+label},timeout=15)
        r.raise_for_status()
        cid = r.json()['case_id']
        created.append(cid)
        return cid

    def turn(cid, text):
        started=time.monotonic()
        r=session.post(BASE+f'/api/scamcheck/cases/{cid}/turns/',json={'request_id':str(uuid.uuid4()),'message':text},timeout=20)
        r.raise_for_status()
        jobid=r.json()['job']['job_id']
        for _ in range(120):
            r=session.get(BASE+f'/api/scamcheck/cases/{cid}/',timeout=15)
            r.raise_for_status()
            data=r.json();job=next(j for j in data['jobs'] if j['job_id']==jobid)
            if job['status'] in ('completed','failed','cancelled'):
                assert job['status']=='completed',job['error']
                reply=data['messages'][-1]
                assert not reply['metadata'].get('degraded'),reply['metadata']
                records.append({'case_id':cid,'job_id':jobid,'input':text,'reply':reply['content'],
                                'duration_ms':round((time.monotonic()-started)*1000)})
                return reply['content']
            time.sleep(1)
        raise TimeoutError('Synthetic chat did not finish in 120 polls')

    try:
        a,b,c=create('A'),create('B'),create('C')
        turn(a,'在这段聊天里，我叫青岚，喜欢羽毛球。请只简短确认，不要调用工具。')
        turn(b,'在这段聊天里，我叫远舟，喜欢游泳。请只简短确认，不要调用工具。')
        ra=turn(a,'这段聊天里我叫什么，喜欢什么运动？请只回答名称和运动，不提其他聊天。')
        rb=turn(b,'这段聊天里我叫什么，喜欢什么运动？请只回答名称和运动，不提其他聊天。')
        rc=turn(c,'我叫什么，喜欢什么运动？只根据这段新聊天回答，不要猜测。')
        checks['a_remembers_own_facts']='青岚' in ra and '羽毛球' in ra and '远舟' not in ra and '游泳' not in ra
        checks['b_remembers_own_facts']='远舟' in rb and '游泳' in rb and '青岚' not in rb and '羽毛球' not in rb
        checks['new_chat_does_not_inherit_facts']=not any(s in rc for s in ['青岚','远舟','羽毛球','游泳'])
        checks['new_chat_acknowledges_unknown']=any(s in rc for s in ['不知道','不清楚','没有','还没','未提供','无法','不能确定','不确定'])
    finally:
        cleanup={}
        for cid in created:
            cleanup[cid]=session.delete(BASE+f'/api/scamcheck/cases/{cid}/',timeout=20).status_code
        result={'model':'qwen4-max','synthetic_turns':len(records),'checks':checks,
                'records':records,'cleanup_status':cleanup,'all_passed':bool(checks) and all(checks.values())}
        (OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps({'path':str(OUT),'checks':checks,'synthetic_turns':len(records),'cleanup_status':cleanup},ensure_ascii=False))
    assert result['all_passed'],checks


if __name__=='__main__':main()
