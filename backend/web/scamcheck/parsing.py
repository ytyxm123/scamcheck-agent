import json
import os
from pathlib import Path
import subprocess
import tempfile
from django.conf import settings
from django.db import transaction
from web.models.scamcheck import ExtractedSegment, Evidence
from .files import controlled_path, private_root
from .privacy import redact


def sanitized(value):
    if isinstance(value,str):return redact(value)
    if isinstance(value,list):return [sanitized(v) for v in value]
    if isinstance(value,dict):return {k:sanitized(v) for k,v in value.items()}
    return value


def parse_artifact(artifact,trace=None,parent_span_id=None,*,ocr_session=None):
    path=controlled_path(artifact.storage_name)
    worker=settings.BASE_DIR/'document_processing/parse_local.py'
    default=settings.BASE_DIR.parent/('.venv-parsing/Scripts/python.exe' if os.name=='nt' else '.venv-parsing/bin/python')
    python=Path(os.getenv('SCAMCHECK_PARSER_PYTHON',str(default)))
    if not python.exists():raise RuntimeError('解析环境未安装；请运行安装脚本')
    artifact.extraction_status='processing';artifact.save(update_fields=['extraction_status'])
    data=None;ocr_mcp_error=None
    if artifact.artifact_type=='image':
        from .mcp_bridge import ocr_artifact
        sp=trace.start_span('mcp','PaddleOCR.ocr',{'server':'PaddleOCR local','count':1}) if trace else None
        if sp:
            sp.parent_span_id=parent_span_id
            trace.flush(sp)
        try:
            data=ocr_artifact(artifact,reuse=ocr_session)
            if trace:trace.end_span(sp,output='Local OCR via real MCP; text omitted.')
        except Exception as exc:
            if ocr_session is not None:ocr_session.close()
            from .mcp_registry import MCPDisabledError
            if isinstance(exc,MCPDisabledError):
                if trace:trace.end_span(sp,status='failed',error='admin_disabled')
                raise  # An explicit disable must not be bypassed by native OCR.
            ocr_mcp_error=type(exc).__name__
            if trace:trace.end_span(sp,status='failed',error=ocr_mcp_error)
    if data is None:
      with tempfile.TemporaryDirectory(dir=private_root()) as temp:
        output=Path(temp)/'parsed.json'
        # No raw parser stderr in logs: document content can occur in third-party diagnostics.
        completed=subprocess.run([str(python),str(worker),str(path),str(output)],
                                 stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                 timeout=int(os.getenv('SCAMCHECK_PARSE_TIMEOUT','240')),
                                 creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        if completed.returncode or not output.exists():raise RuntimeError('解析进程失败')
        data=json.loads(output.read_text(encoding='utf8'))
    data=sanitized(data)
    if ocr_mcp_error:data.setdefault('structured_content',{})['ocr_mcp_fallback_error']=ocr_mcp_error
    if data['status']!='completed':raise RuntimeError('解析失败：'+data.get('error','unknown'))
    segments=data.get('segments',[])[:10000]
    with transaction.atomic():
        for s in segments:
            segment=artifact.segments.filter(text=s['text'],paragraph_index=s['paragraph_index'],page_number=s['page_number']).first()
            if segment is None:segment=ExtractedSegment.objects.create(artifact=artifact,**s)
            existing=Evidence.objects.filter(case=artifact.case,artifact=artifact,evidence_type=s['source_type'],content=s['text'],
                 source_location__paragraph_index=s['paragraph_index'],source_location__page_number=s['page_number']).first()
            if existing is None:Evidence.objects.create(case=artifact.case,artifact=artifact,evidence_type=s['source_type'],
                content=s['text'],source_location={'segment_id':str(segment.id),'page_number':s['page_number'],
                 'paragraph_index':s['paragraph_index'],'bounding_box':s['bounding_box'],'location':s.get('location',{})},
                extraction_method=data['engine'],confidence=s['extraction_confidence'],verification_status='extracted_unverified')
        artifact.extracted_text='\n'.join(s['text'] for s in segments)[:150000]
        artifact.structured_content=data.get('structured_content',{})
        artifact.extraction_engine=data['engine'];artifact.extraction_status='completed';artifact.error=''
        artifact.save()
    return {'segments':len(segments),'engine':data['engine'],'duration_ms':data['duration_ms']}
