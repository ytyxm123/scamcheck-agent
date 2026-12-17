"""Durable read-only dispatch ledger and grounded MCP evidence.

Completed means committed locally; a crash between external execution and commit
can still cause a read-only re-execution. No exactly-once side effect guarantee.
"""
import hashlib
import json
import time
from django.db import transaction
from django.utils.timezone import now
from web.models.scamcheck import ToolInvocation, Evidence
from .parsing import sanitized


def signature(name,arguments):
    return hashlib.sha256(json.dumps({'name':name,'arguments':arguments},sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def invoke(job, trace, parent_span_id, name, arguments, domains):
    item, replayed = dispatch(job, trace, parent_span_id, name, arguments, domains)
    return item.result, replayed


def dispatch(job, trace, parent_span_id, name, arguments, domains, *, security_session=None):
    from . import internal_tools, mcp_bridge
    sig=signature(name,arguments)
    existing=ToolInvocation.objects.filter(job=job,signature=sig).first()
    if existing and existing.status!='running':return existing,True
    kind='mcp' if name in mcp_bridge.SECURITY_TOOLS else 'tool'
    item=existing or ToolInvocation.objects.create(case=job.case,job=job,signature=sig,name=name,kind=kind,
        arguments_hash=hashlib.sha256(json.dumps(arguments,sort_keys=True).encode()).hexdigest())
    sp=trace.start_span(kind,name,{'tool':name});sp.parent_span_id=parent_span_id
    sp.metadata={'invocation_id':str(item.id),'arguments_hash':item.arguments_hash,'resumed_incomplete':bool(existing)}
    trace.flush(sp)
    start=time.monotonic()
    try:
        if kind == 'mcp':
            options = {'session': security_session} if security_session is not None else {}
            result = mcp_bridge.call(job.case, domains, name, arguments, **options)
        else:
            result = internal_tools.execute(job.case, name, arguments)
        status='unknown' if result.get('status')=='unknown' else 'completed'
        error=result.get('error','') if status=='unknown' else ''
    except Exception as exc:
        status='failed';error=type(exc).__name__;result={'status':'unknown','error':error}
    result=sanitized(result)
    # Evidence, completed ledger and final Span are committed together.
    with transaction.atomic():
        if kind=='mcp' and (result.get('protocol_status')=='completed' or result.get('status')=='completed'):
            Evidence.objects.get_or_create(case=job.case,invocation=item,defaults={'evidence_type':'mcp_observation',
                'content':json.dumps(result.get('result',{}),ensure_ascii=False),'extraction_method':'MCP:'+name,
                'verification_status':'observed_tool_result','source_location':{'tool':name,'invocation_id':str(item.id),'checked_at':now().isoformat()}})
        item.result=result;item.status=status;item.error=error;item.ended_at=now()
        item.retry_count=result.get('retry_count',0)+(1 if existing else 0)
        item.duration_ms=int((time.monotonic()-start)*1000);item.span_id=sp.span_id;item.save()
        sp.metadata.update(status=status,retry_count=item.retry_count,input_schema=result.get('input_schema',{}))
        if kind=='mcp':sp.metadata['server']=result.get('server','ScamCheck Security')
        trace.end_span(sp,status='success' if status=='completed' else 'failed',error=error,output='Result committed; source content omitted.')
    return item,False
