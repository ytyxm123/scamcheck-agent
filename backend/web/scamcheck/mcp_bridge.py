"""Reuse AIFriends connection building and real SDK sessions, scoped to this case."""
import asyncio
import json
import logging
import os
from pathlib import Path
import sys
import time
from contextlib import ExitStack
from datetime import timedelta
from anyio.from_thread import start_blocking_portal
from langchain_mcp_adapters.sessions import create_session
from web.mcp.client import build_connection
from web.models.mcp import McpServer
from .files import private_root
from .mcp_registry import (SECURITY_TOOLS, SECURITY_SERVER, OCR_SERVER,
                          require_enabled, security_tool_names, runtime_success,
                          runtime_failure, MCPDisabledError)

logger = logging.getLogger(__name__)


def validate_security_result(name,value):
    """Conservative tool-specific envelope validation, including unknown responses."""
    if not isinstance(value,dict):raise ValueError('MCP返回必须为结构化对象')
    if value.get('status')=='unknown':
        if not any(k in value for k in ('error_type','http_status','handshake')):raise ValueError('未知结果缺少原因')
        return
    required={'dns_lookup':('domain','records'),'tls_certificate_inspect':('domain','handshake','expired','domain_matches'),
              'rdap_lookup':('domain','available','status'),'domain_similarity_check':('domain','verification_status','malicious'),
              'qr_payload_decode':('artifact_id','payloads','opened')}
    if any(k not in value for k in required[name]):raise ValueError('MCP返回结构缺少字段')
    if name=='dns_lookup' and not isinstance(value['records'],dict):raise ValueError('DNS记录结构错误')
    if name=='qr_payload_decode' and (not isinstance(value['payloads'],list) or value['opened'] is not False):raise ValueError('QR结果违反只解码约束')


def security_connection(case, domains):
    path=Path(__file__).resolve().parents[2]/'mcp_servers/scamcheck_security/server.py'
    environment={'PYTHONPATH':str(path.parents[2]),'SCAMCHECK_ALLOWED_DOMAINS':json.dumps(sorted(set(domains))),
                 'SCAMCHECK_NETWORK_MODE':os.getenv('SCAMCHECK_NETWORK_MODE','live'),
                 'SCAMCHECK_PRIVATE_ROOT':str(private_root()),
                 'SCAMCHECK_ARTIFACT_FILES':json.dumps({str(a.id):a.storage_name for a in case.artifacts.filter(artifact_type='image')})}
    server=McpServer(name='ScamCheck Security',transport='stdio',command=sys.executable,args=[str(path)],env=environment)
    return build_connection(server)


async def session_call(connection,name,arguments,server_name='ScamCheck Security'):
    async with create_session(connection) as session:
        await session.initialize()
        tools=(await session.list_tools()).tools
        if name is None:return [{'name':t.name,'description':t.description,'input_schema':t.inputSchema} for t in tools]
        schema=next((t.inputSchema for t in tools if t.name==name),None)
        if schema is None:raise ValueError('工具未被服务发现')
        # SDK server validates schema too; allowlist is independent of model output.
        return await call_session_tool(session,name,arguments,schema,server_name)


async def call_session_tool(session,name,arguments,schema,server_name):
    result=await session.call_tool(name,arguments)
    if result.isError:raise RuntimeError('MCP工具执行失败')
    structured=getattr(result,'structuredContent',None)
    if structured is None:
        texts=[c.text for c in result.content if getattr(c,'type','')=='text']
        structured=json.loads('\n'.join(texts)) if texts else {}
    return {'server':server_name,'tool':name,'input_schema':schema,'result':structured}


def ocr_memory_pressure(min_available_mib=256):
    # Keep an idle OCR model only while the host has enough room for other requests.
    if sys.platform != 'linux':
        return False
    try:
        with Path('/proc/meminfo').open(encoding='ascii') as info:
            for line in info:
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1]) < min_available_mib * 1024
    except (OSError, ValueError, IndexError):
        pass
    return False


class OCRSession:
    """One worker-owned OCR process, with an idle deadline and no saved input."""

    def __init__(self, idle_seconds=1200):
        self.idle_seconds=idle_seconds
        self.last_pressure_check=0.0
        self.resources=ExitStack()
        self.session=None
        self.last_use=None

    def close(self):
        try:
            self.resources.close()
        except Exception as exc:
            logger.warning('OCR session close failed: %s',type(exc).__name__)
        finally:
            self.session=None
            self.last_use=None

    def expire(self):
        if self.last_use is None:
            return
        now = time.monotonic()
        if now-self.last_use >= self.idle_seconds:
            self.close()
        elif now-self.last_pressure_check >= 10:
            self.last_pressure_check = now
            if ocr_memory_pressure():
                self.close()

    async def schema_for_ocr(self):
        await self.session.initialize()
        tools=(await self.session.list_tools()).tools
        schema=next((item.inputSchema for item in tools if item.name=='ocr'),None)
        if schema is None:raise ValueError('OCR工具未被服务发现')
        return schema

    def call(self,connection,arguments):
        self.expire()
        deadline=time.monotonic()+180
        try:
            if self.session is None:
                self.portal=self.resources.enter_context(start_blocking_portal())
                self.session=self.resources.enter_context(
                    self.portal.wrap_async_context_manager(create_session(connection)))
                self.schema=self.portal.call(asyncio.wait_for,self.schema_for_ocr(),deadline-time.monotonic())
            output=self.portal.call(asyncio.wait_for,call_session_tool(
                self.session,'ocr',arguments,self.schema,OCR_SERVER),deadline-time.monotonic())
        except Exception:
            # Discard transport state after timeouts, tool failures or EOF.
            self.close()
            raise
        self.last_use=time.monotonic()
        return output


class SecuritySession:
    """One investigation's authorized connection and tool schemas."""

    def __init__(self):
        self.resources = ExitStack()
        self.session = None
        self.scope = None

    def close(self):
        try:
            self.resources.close()
        except Exception as exc:
            logger.warning('Security session close failed: %s', type(exc).__name__)
        finally:
            self.session = None
            self.scope = None

    async def load_tools(self):
        await self.session.initialize()
        return (await self.session.list_tools()).tools

    def request(self, case, domains, name, arguments, timeout):
        deadline = time.monotonic() + timeout
        scope = (case.pk, tuple(sorted(set(domains))))
        try:
            if self.session is not None and self.scope != scope:
                self.close()
            if self.session is None:
                connection = security_connection(case, domains)
                self.portal = self.resources.enter_context(start_blocking_portal())
                self.session = self.resources.enter_context(
                    self.portal.wrap_async_context_manager(create_session(connection)),
                )
                self.tools = self.portal.call(asyncio.wait_for, self.load_tools(), deadline-time.monotonic())
                self.scope = scope
            if name is None:
                return [{'name': tool.name, 'description': tool.description, 'input_schema': tool.inputSchema}
                        for tool in self.tools]
            schema = next((tool.inputSchema for tool in self.tools if tool.name == name), None)
            if schema is None:
                raise ValueError('工具未被服务发现')
            return self.portal.call(
                asyncio.wait_for, call_session_tool(self.session, name, arguments, schema, SECURITY_SERVER),
                deadline-time.monotonic(),
            )
        except Exception:
            self.close()
            raise


def security_request(case, domains, name, arguments, timeout, session):
    if session is not None:
        return session.request(case, domains, name, arguments, timeout)
    return asyncio.run(asyncio.wait_for(session_call(security_connection(case, domains), name, arguments), timeout))


def discover(case,domains,*,session=None):
    server=require_enabled(SECURITY_SERVER)
    try:
        tools=security_request(case, domains, None, {}, 15, session)
        runtime_success(server)
        enabled=security_tool_names()
        return [t for t in tools if t['name'] in enabled]
    except Exception as exc:
        runtime_failure(server,exc)
        raise


def call(case,domains,name,arguments,*,session=None):
    if name not in SECURITY_TOOLS:raise ValueError('工具未授权')
    if os.getenv('SCAMCHECK_NETWORK_MODE')=='offline' and name in {'dns_lookup','tls_certificate_inspect','rdap_lookup'}:
        return {'server':'ScamCheck Security','tool':name,'status':'unknown','protocol_status':'blocked_by_policy',
                'error':'offline_policy','retry_count':0,'duration_ms':0}
    try:
        server=require_enabled(SECURITY_SERVER,name)
    except MCPDisabledError:
        return {'server':SECURITY_SERVER,'tool':name,'status':'unknown','protocol_status':'blocked_by_policy',
                'error':'admin_disabled','retry_count':0,'duration_ms':0}
    # All tools are read-only: at most one retry, same scoped grants each time.
    start=time.monotonic()
    for attempt in range(2):
        try:
            remaining = 25 - (time.monotonic() - start)
            if remaining <= 0:
                raise TimeoutError('security_tool_deadline')
            result = security_request(case, domains, name, arguments, remaining, session)
            validate_security_result(name,result.get('result'))
            runtime_success(server)
            verification_unknown=isinstance(result.get('result'),dict) and result['result'].get('status')=='unknown'
            return {**result,'status':'unknown' if verification_unknown else 'completed','protocol_status':'completed',
                    'retry_count':attempt,'duration_ms':int((time.monotonic()-start)*1000),
                    **({'error':result['result'].get('error_type') or ('http_'+str(result['result']['http_status']) if result['result'].get('http_status') else 'verification_unknown')} if verification_unknown else {})}
        except (ValueError,RuntimeError) as exc:
            runtime_failure(server,exc)
            return {'server':'ScamCheck Security','tool':name,'status':'unknown','error':'invalid_or_tool_error','retry_count':attempt,'duration_ms':int((time.monotonic()-start)*1000)}
        except Exception as exc:
            # AnyIO task groups can wrap JSON/schema failures while closing sessions.
            # They remain invalid data, not transport faults worth retrying.
            def leaves(error):
                if isinstance(error,BaseExceptionGroup):return [leaf for sub in error.exceptions for leaf in leaves(sub)]
                return [error]
            errors=leaves(exc)
            if errors and all(isinstance(error,(ValueError,RuntimeError)) for error in errors):
                runtime_failure(server,exc)
                return {'server':'ScamCheck Security','tool':name,'status':'unknown','error':'invalid_or_tool_error',
                    'error_types':sorted({type(error).__name__ for error in errors}),'retry_count':attempt,'duration_ms':int((time.monotonic()-start)*1000)}
            if attempt:
                runtime_failure(server,exc)
                return {'server':'ScamCheck Security','tool':name,'status':'unknown','error':type(exc).__name__,'retry_count':attempt,'duration_ms':int((time.monotonic()-start)*1000)}


def ocr_artifact(artifact,*,reuse=None):
    started=time.monotonic()
    from django.conf import settings
    from .files import controlled_path
    try:
        registry_server=require_enabled(OCR_SERVER,'ocr')
    except MCPDisabledError:
        if reuse is not None:reuse.close()
        raise
    base=settings.BASE_DIR.parent
    python=base/('.venv-parsing/Scripts/python.exe' if os.name=='nt' else '.venv-parsing/bin/python')
    config=base/'deploy/ocr-mobile.yaml'
    if not config.exists():raise ValueError('OCR本地产线配置缺失')
    server=McpServer(name='PaddleOCR local',transport='stdio',command=str(python),
        args=[str(base/'backend/document_processing/ocr_mcp_entry.py'),'--model','PP-OCRv5','--device','cpu','--pipeline_config',str(config)],
        env={'PADDLEOCR_MCP_PPOCR_SOURCE':'local','PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK':'True',
             'FLAGS_use_mkldnn':'0','OMP_NUM_THREADS':'2'})
    connection=build_connection(server)
    # MCP's default read deadline is shorter than the existing OCR cold-start
    # budget. Match it explicitly; keep the outer 180s bound unchanged.
    connection['session_kwargs']={'read_timeout_seconds':timedelta(seconds=180)}
    try:
        arguments={'input_data':str(controlled_path(artifact.storage_name)),'output_mode':'detailed','return_images':False}
        if reuse is None:
            result=asyncio.run(asyncio.wait_for(session_call(connection,'ocr',arguments,server_name=OCR_SERVER),timeout=180))
        else:
            result=reuse.call(connection,arguments)
    except Exception as exc:
        runtime_failure(registry_server,exc)
        raise
    runtime_success(registry_server)
    value=result['result']
    # FastMCP may wrap string-returning tools under result.
    if isinstance(value,dict) and isinstance(value.get('result'),str):value=json.loads(value['result'])
    if isinstance(value,str):value=json.loads(value)
    segments=[]
    for i,line in enumerate(value.get('text_lines',[])):
        box=line.get('bbox')
        if isinstance(box,list) and len(box)==4 and isinstance(box[0],(float,int)):
            x1,y1,x2,y2=box;box=[[x1,y1],[x2,y1],[x2,y2],[x1,y2]]
        segments.append({'text':line['text'],'page_number':1,'paragraph_index':i,'bounding_box':box,
                         'extraction_confidence':line.get('confidence'),'source_type':'ocr','location':{'image':1}})
    return {'status':'completed','engine':'PaddleOCR official MCP + CPU compatibility shim / PP-OCRv5 mobile',
            'duration_ms':int((time.monotonic()-started)*1000),
            'segments':segments,'structured_content':{'page_count':1,'ocr_transport':'MCP stdio','schema':result['input_schema']}}
