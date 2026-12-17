"""Single lightweight DB-queue worker, leased jobs survive process restarts."""
from datetime import timedelta
import time
from django.core.management.base import BaseCommand
from django.db import OperationalError, transaction
from django.db.models import Q
from django.utils.timezone import now
from web.models.scamcheck import InvestigationJob, Artifact
from web.models.user import UserProfile
from web.observability.recorder import TraceRecorder
from web.scamcheck.parsing import parse_artifact
from web.scamcheck.files import controlled_path


def purge_expired_files():
    import os
    cutoff=now()-timedelta(hours=int(os.getenv('SCAMCHECK_ORIGINAL_TTL_HOURS','24')))
    for a in Artifact.objects.filter(created_at__lt=cutoff).exclude(storage_name=''):
        controlled_path(a.storage_name).unlink(missing_ok=True)


def run_one(ocr_session=None):
    ready = Q(status='pending') | Q(status='processing', lease_until__lt=now())
    if not InvestigationJob.objects.filter(ready).exists():
        return False
    with transaction.atomic():
        InvestigationJob.objects.filter(status='processing',lease_until__lt=now(),retry_count__gte=2).update(status='failed',error='lease_exhausted')
        expired=InvestigationJob.objects.filter(status='processing',lease_until__lt=now(),retry_count__lt=2)
        for item in expired:
            item.status='pending';item.retry_count+=1;item.save()
        job=InvestigationJob.objects.select_for_update().filter(status='pending').order_by('-kind','created_at').first()
        if not job:return False
        job.status='processing';job.lease_until=now()+timedelta(minutes=10);job.save()
    try:
        if job.kind=='parse':
            if ocr_session is not None and job.artifact.artifact_type!='image':
                ocr_session.close()
            profile,_=UserProfile.objects.get_or_create(user=job.case.owner)
            trace=TraceRecorder(user=profile,message=f'Parse artifact={job.artifact_id}',durable=True,resume_trace_id=job.trace_id)
            job.trace_id=trace.trace_id;job.save(update_fields=['trace_id','updated_at'])
            try:
                root=trace.durable_root('parse_request',{'count':1})
                with trace.span('tool','artifact_parsing',{'count':1}) as sp:
                    sp.parent_span_id=root.span_id;trace.flush(sp)
                    job.artifact.refresh_from_db()
                    if job.artifact.extraction_status=='completed':
                        result={'segments':job.artifact.segments.count(),'engine':job.artifact.extraction_engine,'replayed_committed':True}
                    else:result=parse_artifact(job.artifact,trace,sp.span_id,ocr_session=ocr_session)
                    if job.artifact.artifact_type=='image':
                        from web.scamcheck import mcp_bridge, internal_tools
                        from web.models.scamcheck import Evidence
                        domains=internal_tools.extract_entities(job.case,internal_tools.EmptyArgs())['domains']
                        from web.scamcheck.invocations import invoke
                        qr,_=invoke(job,trace,sp.span_id,'qr_payload_decode',{'artifact_id':str(job.artifact.id)},domains)
                        if qr.get('status')=='completed':
                            job.artifact.refresh_from_db()
                            job.artifact.structured_content['qr']=qr['result'];job.artifact.save(update_fields=['structured_content'])
                            for payload in qr['result'].get('payloads',[]):
                                from web.scamcheck.privacy import redact
                                invocation=job.tool_invocations.get(name='qr_payload_decode')
                                Evidence.objects.get_or_create(case=job.case,artifact=job.artifact,invocation=invocation,evidence_type='qr_payload',
                                    content=redact(payload['text']),defaults={'extraction_method':'MCP:qr_payload_decode',
                                    'source_location':{'artifact_id':str(job.artifact.id),'image':1},'verification_status':'decoded_not_opened'})
                    sp.output='Structured segments extracted; document content omitted.'
                trace.end_span(root,output='Parse request completed.')
                trace.finish(output='Artifact parsing completed.')
                job.progress=[{'name':sp.name,'status':'completed' if sp.status=='success' else 'failed',
                               'duration_ms':int((sp.ended_at-sp.started_at).total_seconds()*1000),
                               'at':sp.ended_at.isoformat()} for sp in trace.spans if sp.ended_at]
            except Exception as exc:
                trace.finish(status='failed',error=type(exc).__name__);raise
        else:
            from web.scamcheck.agent import Investigation
            from web.scamcheck.chat import ChatInvestigation
            from web.scamcheck.control import check_cancel
            check_cancel(job)
            if job.case.jobs.filter(kind='parse',status__in=['pending','processing']).exclude(pk=job.pk).exists():
                job.status='pending';job.save();return True
            result=(ChatInvestigation(job) if job.kind=='chat' else Investigation(job)).run()
            check_cancel(job)
        job.result=result;job.status='completed';job.error=''
    except Exception as exc:
        from web.scamcheck.control import GenerationCancelled
        job.status='cancelled' if isinstance(exc,GenerationCancelled) else 'failed';job.error='' if job.status=='cancelled' else type(exc).__name__
        if job.response_message and job.response_message.case_id==job.case_id:
            job.response_message.status='stopped' if job.status=='cancelled' else 'failed';job.response_message.save(update_fields=['status'])
        if job.artifact:
            job.artifact.extraction_status='failed';job.artifact.error=type(exc).__name__;job.artifact.save()
    job.refresh_from_db(fields=['cancel_requested'])
    job.lease_until=None;job.save()
    return True


class Command(BaseCommand):
    help='Process ScamCheck parsing/investigation jobs. Run one worker per SQLite deployment.'
    def add_arguments(self,parser):parser.add_argument('--once',action='store_true')
    def handle(self,*args,**options):
        if options['once']:
            purge_expired_files()
            run_one()
            return
        from web.scamcheck.mcp_bridge import OCRSession
        ocr_session=OCRSession()
        next_cleanup = 0.0
        try:
            while True:
                ocr_session.expire()
                now = time.monotonic()
                if now >= next_cleanup:
                    purge_expired_files()
                    next_cleanup = now + 60
                try:
                    if run_one(ocr_session):
                        continue
                except OperationalError as exc:
                    if 'database is locked' not in str(exc).lower():
                        raise
                time.sleep(0.35)
        finally:
            ocr_session.close()
