"""Chat turns reuse Case, private artifacts, queue and authorization."""
import hashlib,json,time,uuid
from pathlib import Path
from django.db import transaction
from django.utils.timezone import now
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from web.models.scamcheck import InvestigationCase,CaseMessage,Artifact,Evidence,InvestigationJob
from .views import owned,case_json,job_json,chat_timing_fields
from .files import validate_file,controlled_path
from .privacy import redact
from .scope import assert_job_scope

class ChatTurn(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,case_id):
        case=owned(request,case_id);content=request.data.get('message',request.data.get('content',''))
        if not isinstance(content,str) or len(content)>10000:return Response({'detail':'消息须为不超过10000字的文本'},status=400)
        try:
            rid=uuid.UUID(str(request.data.get('request_id','')))
            ids=request.data.get('artifact_ids',[])
            if isinstance(ids,str):ids=json.loads(ids)
            if not isinstance(ids,list) or len(ids)>20:raise ValueError()
            ids=list(dict.fromkeys(str(uuid.UUID(str(i))) for i in ids))
        except (ValueError,TypeError):return Response({'detail':'请求标识或附件参数无效'},status=400)
        files=request.FILES.getlist('attachments')
        if len(files)+len(ids)>20:return Response({'detail':'每轮最多20个附件'},status=400)
        prepared=[]
        try:
            for upload in files:
                data=upload.read(20*1024*1024+1);info=validate_file(upload.name,data)
                if upload.content_type not in (info['mime_type'],'application/octet-stream',''):raise ValueError('文件MIME不匹配')
                prepared.append((upload.name,data,info))
        except Exception as exc:return Response({'detail':str(exc) if isinstance(exc,ValueError) else '文件校验失败'},status=400)
        fingerprint=hashlib.sha256(json.dumps({'content':content.strip(),'ids':sorted(ids),'files':sorted(i['sha256'] for _,_,i in prepared)},ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        written=[]
        try:
            with transaction.atomic():
                case=InvestigationCase.objects.select_for_update().get(pk=case.pk)
                previous=case.messages.filter(request_id=rid,role='user').first()
                if previous:
                    if previous.metadata.get('submission_hash')!=fingerprint:return Response({'detail':'同一请求标识不能用于不同消息'},status=409)
                    job=previous.jobs.get(kind='chat');return Response({'message_id':previous.id,'job':job_json(job,request.user.is_staff),'deduplicated':True})
                if case.jobs.filter(kind__in=['chat','investigate'],status__in=['pending','processing']).exists():return Response({'detail':'当前聊天仍在回复，请先停止或等待完成'},status=409)
                chosen=list(case.artifacts.filter(id__in=ids))
                if len(chosen)!=len(ids):return Response({'detail':'附件不属于当前聊天'},status=400)
                if not content.strip() and not chosen and not prepared:return Response({'detail':'请输入消息或添加附件'},status=400)
                hashes={a.file_hash for a in case.artifacts.all()}
                if len(hashes|{i['sha256'] for _,_,i in prepared})>20:return Response({'detail':'每个聊天最多20个不同文件'},status=400)
                for name,data,info in prepared:
                    a=case.artifacts.filter(file_hash=info['sha256']).first()
                    if a is None:
                        a=Artifact.objects.create(case=case,artifact_type='image' if info['mime_type'].startswith('image/') else 'document',original_filename=Path(name).name[:200],mime_type=info['mime_type'],file_hash=info['sha256'])
                        a.storage_name=f'{case.id}/{a.id}.{info["extension"]}';path=controlled_path(a.storage_name);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);written.append(path);a.save()
                        InvestigationJob.objects.create(case=case,artifact=a,kind='parse')
                    if a not in chosen:chosen.append(a)
                text=redact(content.strip())
                message=CaseMessage.objects.create(case=case,role='user',content=text,request_id=rid,metadata={'submission_hash':fingerprint,'user_instruction':text,'file_only':not bool(text)})
                message.artifacts.set(chosen)
                if text:Evidence.objects.create(case=case,evidence_type='user_statement',content=text,extraction_method='direct_text',source_location={'message_id':message.id,'message_revision':case.revision+1},verification_status='user_provided')
                if case.title in ['新的信息核验','新聊天']:
                    case.title=(text or ('核验 '+chosen[0].original_filename)).replace('\n',' ')[:28]
                case.revision+=1;case.save(update_fields=['title','revision','updated_at'])
                response=CaseMessage.objects.create(case=case,role='assistant',content='',status='pending')
                job=InvestigationJob.objects.create(case=case,kind='chat',message=message,response_message=response)
            return Response({'conversation_id':str(case.id),'message_id':message.id,'artifact_ids':[str(a.id) for a in chosen],'upload_status':'stored','job':job_json(job,request.user.is_staff),'deduplicated':False},status=202)
        except Exception:
            for path in written:path.unlink(missing_ok=True)
            raise

class CancelChat(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,job_id):
        with transaction.atomic():
            job=get_object_or_404(InvestigationJob.objects.select_for_update(),pk=job_id,case__owner=request.user,kind='chat')
            try:assert_job_scope(job)
            except ValueError:return Response({'detail':'聊天任务关联异常，请重新发送消息。'},status=409)
            if job.status in ['completed','failed','cancelled']:return Response(job_json(job,request.user.is_staff))
            job.cancel_requested=True
            if job.status=='pending':
                job.status='cancelled'
                if job.response_message:job.response_message.status='stopped';job.response_message.save(update_fields=['status'])
            job.save(update_fields=['cancel_requested','status','updated_at'])
        return Response(job_json(job,request.user.is_staff))

class ChatEvents(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,job_id):
        job=get_object_or_404(InvestigationJob,pk=job_id,case__owner=request.user,kind='chat')
        try:assert_job_scope(job)
        except ValueError:return Response({'detail':'聊天任务关联异常，请重新发送消息。'},status=409)
        scope={'conversation_id':str(job.case_id),'job_id':str(job.id)}
        # Offset is per connection; replay a snapshot to restore partial text, never rerun a job.
        def events():
            previous='';last='';started=time.monotonic()
            while time.monotonic()-started<600:
                job.refresh_from_db();message=CaseMessage.objects.get(pk=job.response_message_id)
                if message.content!=previous:
                    if message.content.startswith(previous):event={'type':'message_delta','delta':message.content[len(previous):],'message_id':message.id}
                    else:event={'type':'message_snapshot','content':message.content,'message_id':message.id}
                    yield 'data: '+json.dumps({**event,**scope},ensure_ascii=False)+'\n\n';previous=message.content
                parsers=list(job.case.jobs.filter(kind='parse',status__in=['pending','processing']).values('status','artifact_id'))
                running=job.tool_invocations.filter(status='running').order_by('-started_at').values_list('name',flat=True).first()
                stage={'dns_lookup':'正在核验网址…','tls_certificate_inspect':'正在核验网址…','rdap_lookup':'正在核验网址…',
                    'domain_similarity_check':'正在核对网址线索…','search_anti_fraud_knowledge':'正在查阅相关防范知识…',
                    'compare_evidence':'正在对比材料…','evaluate_risk_signals':'正在检查可疑要求…'}.get(running,'正在整理回复…')
                payload={'type':'agent_status','status':job.status,'cancelling':job.cancel_requested,'artifacts_processing':len(parsers),
                    'stage':('正在读取附件…' if parsers else stage),'message_id':message.id}
                encoded=json.dumps({**payload,**scope},ensure_ascii=False)
                if encoded!=last:yield 'data: '+encoded+'\n\n';last=encoded
                if job.status in ['completed','failed','cancelled']:
                    yield 'data: '+json.dumps({'type':'message_done','status':job.status,'message_id':message.id,**scope,**chat_timing_fields(job)},ensure_ascii=False)+'\n\n'
                    yield 'data: [DONE]\n\n';return
                yield ': heartbeat\n\n';time.sleep(.25)
            yield 'data: '+json.dumps({'type':'error','detail':'连接已到时，请重新打开聊天查看真实任务状态。',**scope},ensure_ascii=False)+'\n\n'
        response=StreamingHttpResponse(events(),content_type='text/event-stream');response['Cache-Control']='no-cache';response['X-Accel-Buffering']='no';return response
