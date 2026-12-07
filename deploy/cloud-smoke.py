"""Real staged/public deployment acceptance using authored synthetic material."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid
import requests

ROOT=Path(__file__).resolve().parents[1]
DOMAIN='app8156.acapp.acwing.com.cn'


def main(base,output,documents=False):
    raw=(Path.home()/'.config/scamcheck/demo-credentials.txt').read_text(encoding='utf8')
    creds=dict(re.findall(r'^(Username|Password):\s*(.+)$',raw,re.M))
    session=requests.Session()
    if base.startswith('http://127.0.0.1'):
        session.headers.update({'Host':DOMAIN,'X-Forwarded-Proto':'https'})
    checks={};start=time.monotonic();cid=None
    r=session.post(base+'/api/user/login/',json={'username':creds['Username'],'password':creds['Password']},timeout=20)
    checks['login']=r.status_code==200
    r.raise_for_status();session.headers['Authorization']='Bearer '+r.json()['access']
    r=session.post(base+'/api/scamcheck/cases/',json={'title':'部署验收（合成材料）'},timeout=20);r.raise_for_status();cid=r.json()['case_id']

    def turn(text,names):
        files=[]
        mime={'.png':'image/png','.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}
        for name in names:
            path=ROOT/'deploy/fixtures'/name;files.append(('attachments',(name,path.read_bytes(),mime[path.suffix])))
        r=session.post(base+f'/api/scamcheck/cases/{cid}/turns/',data={'message':text,'request_id':str(uuid.uuid4())},files=files,timeout=30)
        r.raise_for_status();receipt=r.json();jid=receipt['job']['job_id'];events=0;stream_start=time.monotonic()
        with session.post(base+f'/api/scamcheck/jobs/{jid}/chat-events/',stream=True,timeout=(15,650)) as stream:
            stream.raise_for_status()
            # requests guesses ISO-8859-1 for text/* without charset; decode
            # complete byte lines as UTF-8, avoiding spurious NEL splits.
            for raw_line in stream.iter_lines(decode_unicode=False):
                line=raw_line.decode('utf8')
                if time.monotonic()-stream_start>600:raise TimeoutError('Acceptance stream budget')
                if line=='data: [DONE]':break
                if line.startswith('data: '):
                    event=json.loads(line[6:]);events+=1
                    if event.get('conversation_id')!=cid:raise ValueError('Foreign SSE event')
        r=session.get(base+f'/api/scamcheck/cases/{cid}/',timeout=20);r.raise_for_status();case=r.json()
        job=next(j for j in case['jobs'] if j['job_id']==jid)
        if job['status']!='completed':raise RuntimeError('Agent job failed: '+job.get('error','unknown'))
        return {'receipt':receipt,'sse_events':events,'elapsed_seconds':round(time.monotonic()-stream_start,2),'snapshot':case}

    first=turn('这是一份合成招聘测试材料。请分析先交培训费的风险，查询现有防范知识，并按需核验 https://example.org 的域名基础信息；DNS或证书正常不代表招聘真实。请引用截图证据。',['recruitment.png'])
    case=first['snapshot'];image=case['artifacts'][0]
    checks.update(real_image_uploaded=len(case['messages'][0]['artifact_ids'])==1,
        image_ocr_completed=image['extraction_status']=='completed' and bool(image['segments']),
        ocr_via_mcp=image['structured_content'].get('ocr_transport')=='MCP stdio',
        sse_stream=first['sse_events']>1,
        agent_reply=bool(case['messages'][-1]['content']),
        image_referenced=bool(case['messages'][-1]['metadata'].get('evidence_ids')),
        model_not_degraded=not case['messages'][-1]['metadata'].get('degraded'))
    followup=turn('刚才截图里要求先交多少钱？请引用已经保存的材料，不要让我重新上传。',[])
    checks['followup_memory']='3000' in followup['snapshot']['messages'][-1]['content']
    last=followup
    if documents:
        last=turn('补充两份合成协议。请从PDF和Word中提取费用金额并引用对应材料。',['agreement.pdf','agreement.docx'])
        parsed=[a for a in last['snapshot']['artifacts'] if a['mime_type']!='image/png']
        checks['pdf_and_docx_parse']=len(parsed)==2 and all(a['extraction_status']=='completed' and a['segments'] for a in parsed)
    checks['ordinary_user_trace_forbidden']=session.get(base+'/api/observability/traces/',timeout=15).status_code==403
    os.chdir(ROOT/'backend');sys.path.insert(0,str(ROOT/'backend'));os.environ['DJANGO_SETTINGS_MODULE']='backend.settings'
    import django
    django.setup()
    from web.models.scamcheck import InvestigationCase
    from web.models.observability import Trace
    target=InvestigationCase.objects.get(pk=cid)
    traces=Trace.objects.filter(trace_id__in=list(target.jobs.values_list('trace_id',flat=True)))
    checks['memory_written']=target.memory_revisions.count()>=2
    checks['trace_spans']=bool(traces.count()) and all(t.spans.exists() for t in traces)
    checks['real_mcp_calls']=target.tool_invocations.filter(kind='mcp',status='completed').exists()
    checks['real_rag_call']=target.tool_invocations.filter(name='search_anti_fraud_knowledge',status='completed').exists()
    result={'base_url':base,'case_id':cid,'all_passed':all(checks.values()),'checks':checks,
            'elapsed_seconds':round(time.monotonic()-start,2),'model':'qwen4-max','real_api_calls':True,
            'tool_counts':list(target.tool_invocations.values('name','status')),
            'artifacts':[{'name':a['original_filename'],'status':a['extraction_status'],'engine':a['extraction_engine'],'segments':len(a['segments'])} for a in last['snapshot']['artifacts']],
            'assistant_reply_excerpt':last['snapshot']['messages'][-1]['content'][:500],
            'trace_count':traces.count(),'memory_revisions':target.memory_revisions.count(),
            'input_tokens':sum(t.input_tokens for t in traces),'output_tokens':sum(t.output_tokens for t in traces)}
    output=Path(output);output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False),flush=True)
    if not result['all_passed']:raise RuntimeError('Acceptance checks failed; public routing must remain unchanged')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--base',default='http://127.0.0.1:8006')
    p.add_argument('--output',default=str(ROOT/'deploy/cloud-smoke-result.json'))
    p.add_argument('--documents',action='store_true');args=p.parse_args();main(args.base,args.output,args.documents)
