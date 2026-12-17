import hashlib
import json
from pathlib import Path
import time
from django.db import transaction
from django.utils.timezone import now
from django.http import FileResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from web.models.scamcheck import InvestigationCase, CaseMessage, Artifact, Evidence, InvestigationJob, CaseMemoryRevision
from .files import validate_file, controlled_path
from .privacy import redact


def owned(request,case_id):return get_object_or_404(InvestigationCase,id=case_id,owner=request.user)


def artifact_json(a):
    return {'artifact_id':str(a.id),'artifact_type':a.artifact_type,'original_filename':a.original_filename,
            'mime_type':a.mime_type,'file_hash':a.file_hash,'extraction_status':a.extraction_status,
            'extracted_text':a.extracted_text,'structured_content':a.structured_content,
            'extraction_engine':a.extraction_engine,'error':a.error,
            'original_available':bool(a.storage_name and controlled_path(a.storage_name).exists()),
            'segments':[{'segment_id':str(s.id),'text':s.text,'page_number':s.page_number,
                         'bounding_box':s.bounding_box,'extraction_confidence':s.extraction_confidence,
                         'paragraph_index':s.paragraph_index,'location':s.location} for s in a.segments.all()[:500]]}


def chat_timing_fields(job):
    finished = job.updated_at if job.status in {'completed', 'failed', 'cancelled'} else None
    return {
        'response_message_id': job.response_message_id,
        'created_at': job.created_at.isoformat(),
        'finished_at': finished.isoformat() if finished else None,
    }


def job_json(job,staff=False):
    value={'job_id':str(job.id),'conversation_id':str(job.case_id),'kind':job.kind,'status':job.status,'progress':job.progress,
           'error':job.error,'retry_count':job.retry_count,'result':job.result}
    if job.kind == 'chat':value.update(chat_timing_fields(job))
    if staff:value['trace_id']=str(job.trace_id) if job.trace_id else None
    return value


def case_json(case,staff=False):
    return {'case_id':str(case.id),'title':case.title,'revision':case.revision,'state':case.state,
            'messages':[{'id':m.id,'role':m.role,'content':m.content,'created_at':m.created_at,'status':m.status,'metadata':m.metadata,
                         'artifact_ids':[str(a.id) for a in m.artifacts.all()]} for m in case.messages.prefetch_related('artifacts').order_by('id')],
            'artifacts':[artifact_json(a) for a in case.artifacts.all()],
            'evidence':[{'evidence_id':str(e.id),'artifact_id':str(e.artifact_id) if e.artifact_id else None,
                         'original_filename':e.artifact.original_filename if e.artifact_id else None,
                         'content':e.content,'source_location':e.source_location,'source_url':e.source_url,
                         'verification_status':e.verification_status,'active':e.active} for e in case.evidence.select_related('artifact').order_by('created_at')[:300]],
            'reports':list(case.reports.order_by('-created_at').values('id','risk_level','revision','content','created_at')[:10]),
            'jobs':[job_json(j,staff) for j in case.jobs.order_by('-created_at')[:10]]}


class CaseList(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        return Response(list(InvestigationCase.objects.filter(owner=request.user).order_by('-updated_at').values('id','title','revision','updated_at')[:100]))
    def post(self,request):
        case=InvestigationCase.objects.create(owner=request.user,title=redact(str(request.data.get('title','新的信息核验')))[:120] or '新的信息核验')
        return Response(case_json(case,request.user.is_staff),status=201)


class CaseDetail(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request,case_id):return Response(case_json(owned(request,case_id),request.user.is_staff))
    def patch(self,request,case_id):
        case=owned(request,case_id);title=request.data.get('title')
        if not isinstance(title,str) or not title.strip() or len(title.strip())>120:return Response({'detail':'标题须为1至120字'},status=400)
        case.title=redact(title.strip());case.save(update_fields=['title','updated_at'])
        return Response(case_json(case,request.user.is_staff))
    def delete(self,request,case_id):
        case=owned(request,case_id)
        if case.jobs.filter(status='processing').exists():return Response({'detail':'任务处理中，请稍后删除'},status=409)
        for artifact in case.artifacts.all():
            if artifact.storage_name:controlled_path(artifact.storage_name).unlink(missing_ok=True)
        from langgraph.checkpoint.sqlite import SqliteSaver
        from .files import private_root
        checkpoint=private_root()/'checkpoints.sqlite3'
        if checkpoint.exists():
            with SqliteSaver.from_conn_string(str(checkpoint)) as saver:saver.delete_thread(str(case.id))
        from web.models.observability import Trace
        Trace.objects.filter(trace_id__in=list(case.jobs.exclude(trace_id=None).values_list('trace_id',flat=True))).delete()
        case.delete()
        return Response(status=204)


class UploadArtifact(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,case_id):
        case=owned(request,case_id)
        upload=request.FILES.get('file')
        if upload is None:return Response({'detail':'请选择文件'},status=400)
        validation_started=now()
        try:
            data=upload.read(20*1024*1024+1)
            info=validate_file(upload.name,data)
            if upload.content_type not in (info['mime_type'],'application/octet-stream'):
                raise ValueError('MIME与实际文件类型不符')
        except (ValueError,UnicodeError,Exception) as exc:
            return Response({'detail':str(exc) if isinstance(exc,ValueError) else '文件校验失败'},status=400)
        with transaction.atomic():
            case=InvestigationCase.objects.select_for_update().get(pk=case.pk)
            existing=case.artifacts.filter(file_hash=info['sha256']).first()
            if existing:return Response({'artifact':artifact_json(existing),'deduplicated':True})
            if case.artifacts.count()>=20:return Response({'detail':'单个调查最多20个文件'},status=400)
            a=Artifact.objects.create(case=case,artifact_type='image' if info['mime_type'].startswith('image/') else 'document',
                original_filename=Path(upload.name).name[:200],mime_type=info['mime_type'],file_hash=info['sha256'])
            a.storage_name=f'{case.id}/{a.id}.{info["extension"]}'
            path=controlled_path(a.storage_name);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            a.save(update_fields=['storage_name'])
            case.revision+=1;case.save(update_fields=['revision','updated_at'])
            job=InvestigationJob.objects.create(case=case,artifact=a,kind='parse')
            from web.models.user import UserProfile
            from web.observability.recorder import TraceRecorder
            profile,_=UserProfile.objects.get_or_create(user=request.user)
            trace=TraceRecorder(user=profile,message=f'Parse artifact={a.id}',durable=True)
            root=trace.durable_root('parse_request',{'count':1});root.started_at=validation_started;trace.flush(root)
            validation=trace.start_span('tool','artifact_validation',{'count':1})
            validation.started_at=validation_started;validation.parent_span_id=root.span_id
            trace.end_span(validation,output='Size, MIME, structure checked before storage.')
            job.trace_id=trace.trace_id;job.save(update_fields=['trace_id','updated_at'])
        return Response({'artifact':artifact_json(a),'job':job_json(job),'deduplicated':False},status=201)


class ArtifactContent(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request,case_id,artifact_id):
        case=owned(request,case_id);a=get_object_or_404(Artifact,case=case,id=artifact_id)
        path=controlled_path(a.storage_name)
        if not path.exists():return Response({'detail':'原文件已删除或超过保留期限'},status=404)
        # Inline preview only for safe raster images; all other originals download.
        response=FileResponse(path.open('rb'),as_attachment=a.artifact_type!='image',filename=a.original_filename,content_type=a.mime_type)
        response['X-Content-Type-Options']='nosniff';response['Cache-Control']='no-store'
        response['Content-Security-Policy']="default-src 'none'; sandbox"
        return response


class ArtifactDelete(APIView):
    permission_classes=[IsAuthenticated]
    def delete(self,request,case_id,artifact_id):
        case=owned(request,case_id);a=get_object_or_404(Artifact,case=case,id=artifact_id)
        if case.jobs.filter(status='processing').exists():return Response({'detail':'调查处理中'},status=409)
        controlled_path(a.storage_name).unlink(missing_ok=True)
        case.evidence.filter(artifact=a).delete();a.delete()
        # Derived reports/memory/ledger may contain the removed file's content. Purge
        # these rather than let a stale cached summary resurrect deleted evidence.
        case.reports.all().delete();case.memory_revisions.all().delete();case.tool_invocations.all().delete()
        case.jobs.update(result={},checkpoint={})
        case.messages.filter(role='assistant').delete();case.state={}
        from langgraph.checkpoint.sqlite import SqliteSaver
        from .files import private_root
        checkpoint=private_root()/'checkpoints.sqlite3'
        if checkpoint.exists():
            with SqliteSaver.from_conn_string(str(checkpoint)) as saver:saver.delete_thread(str(case.id))
        case.revision+=1;case.save(update_fields=['revision','state','updated_at'])
        return Response(status=204)


class SubmitMessage(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,case_id):
        case=owned(request,case_id)
        text=redact(str(request.data.get('content','')).strip())
        if len(text)>10000:return Response({'detail':'文本不能超过10000字'},status=400)
        with transaction.atomic():
            case=InvestigationCase.objects.select_for_update().get(pk=case.pk)
            if case.jobs.filter(kind__in=['investigate','chat'],status__in=['pending','processing']).exists():return Response({'detail':'本调查已有任务，请等待完成'},status=409)
            if not text and not case.artifacts.exists():return Response({'detail':'请输入内容或上传文件'},status=400)
            before={'active_ids':[str(x) for x in case.evidence.filter(active=True).values_list('id',flat=True)]}
            corrections=request.data.get('correction_evidence_ids',[])
            if not isinstance(corrections,list) or len(corrections)>50:return Response({'detail':'更正参数无效'},status=400)
            from uuid import UUID
            try:corrections=[str(UUID(str(v))) for v in corrections]
            except (ValueError,TypeError):return Response({'detail':'更正线索标识无效'},status=400)
            if corrections:case.evidence.filter(id__in=corrections).update(active=False)
            if text:
                if case.title=='新的信息核验':case.title=text.replace('\n',' ')[:28]
                CaseMessage.objects.create(case=case,role='user',content=text)
                Evidence.objects.create(case=case,evidence_type='user_statement',content=text,
                    extraction_method='direct_text',source_location={'message_revision':case.revision+1},verification_status='user_provided')
            case.revision+=1;case.save(update_fields=['title','revision','updated_at'])
            if corrections:CaseMemoryRevision.objects.create(case=case,revision=case.revision,before=before,
                after={'superseded_ids':corrections},reason='user_explicit_correction')
            job=InvestigationJob.objects.create(case=case,kind='investigate')
            from web.models.user import UserProfile
            from web.observability.recorder import TraceRecorder
            from web.views.friend.message.memory.config import setting
            profile,_=UserProfile.objects.get_or_create(user=request.user)
            trace=TraceRecorder(user=profile,message=f'ScamCheck case={case.id} revision={case.revision}',model=setting('MODEL'),durable=True)
            root=trace.durable_root('investigation',{'count':case.artifacts.count()})
            received=trace.start_span('tool','request_received',{'count':1});received.parent_span_id=root.span_id
            trace.end_span(received,output='Authenticated, case ownership checked, material committed and job queued.')
            job.trace_id=trace.trace_id;job.save(update_fields=['trace_id','updated_at'])
        return Response(job_json(job,request.user.is_staff),status=202)


class JobDetail(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request,job_id):
        job=get_object_or_404(InvestigationJob,id=job_id,case__owner=request.user)
        return Response(job_json(job,request.user.is_staff))
    def post(self,request,job_id):
        job=get_object_or_404(InvestigationJob,id=job_id,case__owner=request.user)
        if job.status!='failed' or job.retry_count>=2:return Response({'detail':'当前任务不能重试'},status=409)
        job.status='pending';job.error='';job.retry_count+=1;job.save()
        return Response(job_json(job,request.user.is_staff))


class JobEvents(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,job_id):
        job=get_object_or_404(InvestigationJob,id=job_id,case__owner=request.user)
        def events():
            last=None
            for _ in range(300):
                job.refresh_from_db()
                payload=job_json(job,request.user.is_staff)
                encoded=json.dumps(payload,ensure_ascii=False)
                if encoded!=last:
                    yield 'data: '+encoded+'\n\n';last=encoded
                else:yield ': heartbeat\n\n'
                if job.status in ['completed','failed']:
                    yield 'data: [DONE]\n\n';return
                time.sleep(1)
            yield 'data: [DONE]\n\n'
        response=StreamingHttpResponse(events(),content_type='text/event-stream')
        response['Cache-Control']='no-cache';response['X-Accel-Buffering']='no'
        return response
