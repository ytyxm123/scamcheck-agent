"""Real MCP + explicitly injected faults/process termination. No fake live results."""
import hashlib,json,os,sys,subprocess,time,shutil,secrets
from pathlib import Path
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'benchmarks/phase7_v1/raw_runs'/('engineering-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));OUT.mkdir(parents=True,exist_ok=False)
RUNTIME=ROOT/'.run/phase7'/OUT.name;RUNTIME.mkdir(parents=True,exist_ok=False)
os.environ['DJANGO_SETTINGS_MODULE']='backend.phase7_settings';os.environ['SCAMCHECK_PHASE7_ROOT']=str(RUNTIME)
sys.path.insert(0,str(ROOT/'backend'))
import django
django.setup()
from django.core.management import call_command
from django.contrib.auth.models import User
from django.utils.timezone import now
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from django.core.files.uploadedfile import SimpleUploadedFile
from langchain_core.messages import AIMessage
from web.models.scamcheck import InvestigationCase,InvestigationJob,Evidence,Artifact
from web.scamcheck import mcp_bridge,internal_tools
from web.scamcheck.files import controlled_path
from web.scamcheck.agent import Investigation

def save(name,data):(OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding='utf8')
def snapshot(job):
    job.refresh_from_db()
    from web.models.observability import Trace
    return {'job_id':str(job.id),'status':job.status,'checkpoint':job.checkpoint,'trace_id':str(job.trace_id),
        'invocations':list(job.tool_invocations.values()),'evidence':list(job.case.evidence.values()),
        'spans':list(Trace.objects.get(trace_id=job.trace_id).spans.values()) if job.trace_id else []}

def scoped_kill_tree(process):
    import psutil
    parent=psutil.Process(process.pid);children=parent.children(recursive=True)
    # Verify the Popen root, then its captured ancestry. Parser runtimes may start
    # library helpers outside the repo; matching their cwd is not a valid owner test.
    if str(ROOT).lower() not in ' '.join(parent.cmdline()).lower():
        raise RuntimeError('Unverified process root; refusing termination')
    owned={parent.pid,*[item.pid for item in children]}
    for item in children:
        if item.ppid() not in owned or item.create_time()<parent.create_time():
            raise RuntimeError('Process ancestry changed; refusing termination')
    for item in reversed(children):
        try:item.kill()
        except psutil.NoSuchProcess:pass
    try:parent.kill()
    except psutil.NoSuchProcess:pass
    process.wait(timeout=15)

def main():
    call_command('migrate',verbosity=0)
    user=User.objects.create_user(username='phase7-engineering',password=secrets.token_urlsafe(24))
    if '--parse-only' in sys.argv:
        parse_probe(user)
        return
    if '--malformed-only' in sys.argv:
        from web.scamcheck.invocations import invoke
        case=InvestigationCase.objects.create(owner=user,title='异常返回结构复验（故障注入）')
        j=InvestigationJob.objects.create(case=case,status='processing');agent=Investigation(j)
        connection={'transport':'stdio','command':sys.executable,'args':[str(ROOT/'benchmarks/phase7_v1/faults/mcp_fault_server.py')],'env':{'PHASE7_FAULT':'malformed'}}
        with patch('web.scamcheck.mcp_bridge.security_connection',return_value=connection):
            result,_=invoke(j,agent.trace,agent.root.span_id,'dns_lookup',{'domain':'example.org'},['example.org'])
        agent.trace.end_span(agent.root);agent.trace.finish();j.status='completed';j.save()
        save('malformed-confirmation.json',{'synthetic_fault':True,'real_protocol':True,'result':result,**snapshot(j)})
        print('RESULT',OUT,flush=True);return
    case=InvestigationCase.objects.create(owner=user,title='真实MCP及结构化调度探针')
    Evidence.objects.create(case=case,evidence_type='user_statement',content='要求先交培训费3000元，核验 https://example.org。',extraction_method='synthetic')
    src=ROOT/'benchmarks/phase7_v1/datasets/qr.png'
    a=Artifact.objects.create(case=case,artifact_type='image',original_filename='qr.png',mime_type='image/png',file_hash=hashlib.sha256(src.read_bytes()).hexdigest(),storage_name='probe-qr.png')
    controlled_path(a.storage_name).write_bytes(src.read_bytes())
    save('live-discovery.json',mcp_bridge.discover(case,['example.org']))
    job=InvestigationJob.objects.create(case=case,status='processing');agent=Investigation(job)
    state=agent.load({});state.update(loop=1,decision={'actions':[]})
    live=[('dns_lookup',{'domain':'example.org'}),('tls_certificate_inspect',{'domain':'example.org'}),('rdap_lookup',{'domain':'example.org'}),('domain_similarity_check',{'domain':'example.org','claimed_brand':'Example'}),('qr_payload_decode',{'artifact_id':str(a.id)})]
    for name,arguments in live:
        state['decision']={'actions':[{'name':name,'arguments':arguments}]};state.update(agent.execute(state))
        save('live-mcp.json',{'kind':'real MCP protocol and real external DNS/TLS/RDAP; scripted Graph execute node, not LLM selection',**snapshot(job)})
        print('live',name,job.tool_invocations.get(name=name).status,flush=True)
    agent.trace.end_span(agent.root);agent.trace.finish();job.status='completed';job.save()
    save('live-mcp-final.json',snapshot(job))
    faultcase=InvestigationCase.objects.create(owner=user,title='故障注入（不是公网结果）')
    faultjob=InvestigationJob.objects.create(case=faultcase,status='processing');faultagent=Investigation(faultjob)
    results=[]
    from web.scamcheck.invocations import invoke
    for mode,name in [('dns_timeout','dns_lookup'),('rdap_429','rdap_lookup'),('tls_fail','tls_certificate_inspect'),('dns_failure','dns_lookup'),('malformed','dns_lookup'),('disconnect','dns_lookup'),('recover','dns_lookup')]:
        connection={'transport':'stdio','command':sys.executable,'args':[str(ROOT/'benchmarks/phase7_v1/faults/mcp_fault_server.py')],
            'env':{'PHASE7_FAULT':mode,'PHASE7_MARKER':str(RUNTIME/'recovery-marker')}}
        # Distinct jobs avoid intentionally deduplicating different injected scenarios.
        j=InvestigationJob.objects.create(case=faultcase,status='processing')
        with patch('web.scamcheck.mcp_bridge.security_connection',return_value=connection):
            result,_=invoke(j,faultagent.trace,faultagent.root.span_id,name,{'domain':'example.org'},['example.org'])
        j.status='completed';j.save();results.append({'test_id':'MCP-FAULT-'+mode,'synthetic_fault':True,'real_protocol':True,'result':result,'invocation':list(j.tool_invocations.values())})
        save('faults.json',results);print('fault',mode,result.get('status'),flush=True)
    faultagent.trace.end_span(faultagent.root);faultagent.trace.finish()
    # Real termination after tool 1 committed, while tool 2 is blocked. Planner stub is explicit.
    c=InvestigationCase.objects.create(owner=user,title='进程中断恢复（测试规划器）');Evidence.objects.create(case=c,evidence_type='text',content='招聘测试，要求先交培训费3000元',extraction_method='synthetic')
    j=InvestigationJob.objects.create(case=c,status='processing');marker=RUNTIME/'interrupt-marker'
    command=[sys.executable,str(ROOT/'scripts/phase7_interrupt_child.py'),'--job',str(j.id),'--marker',str(marker)]
    with (OUT/'interrupt-child.log').open('w',encoding='utf8') as log:
        process=subprocess.Popen(command,cwd=ROOT/'backend',env=os.environ.copy(),stdout=log,stderr=log)
        deadline=time.monotonic()+60
        while not marker.exists() and process.poll() is None and time.monotonic()<deadline:time.sleep(.2)
        if not marker.exists():raise RuntimeError('No interrupt boundary reached')
        before=snapshot(j);scoped_kill_tree(process);save('interrupt-before.json',before)
        j.refresh_from_db();j.retry_count=1;j.save(update_fields=['retry_count'])
        restarted=subprocess.run(command+['--resume'],cwd=ROOT/'backend',env=os.environ.copy(),stdout=log,stderr=log,timeout=90)
    after=snapshot(j);save('interrupt-after.json',after)
    first=next(i for i in before['invocations'] if i['name']=='extract_entities')
    recovered=next(i for i in after['invocations'] if i['name']=='extract_entities')
    save('interrupt-result.json',{'test_id':'MEM-CRASH-TOOL','planner':'explicit deterministic test stub','real_process_killed':True,'same_case':str(c.id),
        'restart_exit':restarted.returncode,'completed_tool_same_invocation':str(first['id'])==str(recovered['id']),
        'completed_tool_same_span':str(first['span_id'])==str(recovered['span_id']),'after_tool_count':len(after['invocations']),
        'retained_evidence':len(before['evidence'])<=len(after['evidence']),'job_status':after['status']})
    parse_probe(user)


def parse_probe(user):
    # Real parser termination through upload/queue. Unfinished parsing is safely rerun.
    client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer '+str(RefreshToken.for_user(user).access_token))
    c=client.post('/api/scamcheck/cases/',{'title':'解析进程中断恢复'},format='json').json();base=f'/api/scamcheck/cases/{c["case_id"]}/'
    src=ROOT/'benchmarks/phase7_v1/datasets/scanned.pdf'
    uploaded=client.post(base+'artifacts/',{'file':SimpleUploadedFile('scanned.pdf',src.read_bytes(),content_type='application/pdf')}).json();j=InvestigationJob.objects.get(pk=uploaded['job']['job_id'])
    with (OUT/'parse-interrupt.log').open('w',encoding='utf8') as log:
        process=subprocess.Popen([sys.executable,'manage.py','scamcheck_worker','--once'],cwd=ROOT/'backend',env=os.environ.copy(),stdout=log,stderr=log)
        import psutil
        deadline=time.monotonic()+60;parser_started=False
        while process.poll() is None and time.monotonic()<deadline:
            children=psutil.Process(process.pid).children(recursive=True)
            if any('parse_local.py' in ' '.join(p.cmdline()) for p in children):parser_started=True;break
            time.sleep(.2)
        if not parser_started:raise RuntimeError('Parser not observed; do not claim interrupted parsing')
        before=snapshot(j);scoped_kill_tree(process);save('parse-interrupt-before.json',before)
        j.refresh_from_db();j.lease_until=now()-timedelta(seconds=1);j.save(update_fields=['lease_until'])
        restart=subprocess.run([sys.executable,'manage.py','scamcheck_worker','--once'],cwd=ROOT/'backend',env=os.environ.copy(),stdout=log,stderr=log,timeout=360)
    j.refresh_from_db();a=j.artifact;a.refresh_from_db()
    save('parse-interrupt-result.json',{'test_id':'MEM-CRASH-PARSE','real_process_killed':True,'restart_exit':restart.returncode,'same_case':str(j.case_id),
        'job_status':j.status,'artifact_status':a.extraction_status,'retry_count':j.retry_count,'segments':a.segments.count(),'evidence':j.case.evidence.count()})
    save('parse-interrupt-after.json',snapshot(j))
    print('RESULT',OUT,flush=True)

if __name__=='__main__':main()
