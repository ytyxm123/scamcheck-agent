"""Phase7 regression/security tests. Faults/model stubs are NOT live benchmarks."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import zipfile
from unittest.mock import patch, Mock, AsyncMock
from django.test import TestCase, SimpleTestCase, override_settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from langchain_core.messages import AIMessage
from web.models.scamcheck import InvestigationCase, InvestigationJob, Evidence, Artifact, RiskReport, CaseMemoryRevision, ToolInvocation
from web.models.user import UserProfile
from web.models.observability import Trace, Span
from web.scamcheck import internal_tools as tools
from web.scamcheck.files import validate_file, controlled_path
from web.scamcheck.network import domain_name, public_json, PinnedHTTPS
from web.scamcheck.mcp_bridge import validate_security_result
from web.scamcheck.invocations import invoke
from web.observability.recorder import TraceRecorder


class Phase7NetworkTests(SimpleTestCase):
    def test_non_http_and_userinfo_rejected(self):
        for url in ['ftp://example.org','file://example.org/etc/passwd','gopher://example.org','https://x:y@example.org','http://example.org:8080']:
            with self.subTest(url=url),self.assertRaises(ValueError):domain_name(url)

    def test_metadata_private_ipv6_rejected(self):
        for host in ['169.254.169.254','127.0.0.1','172.16.0.1','192.168.1.1','10.0.0.1','localhost','::1','fe80::1']:
            with self.subTest(host=host),self.assertRaises(ValueError):domain_name(host)

    def test_redirect_internal_rechecked(self):
        conn=Mock();conn.getresponse.return_value.status=302
        conn.getresponse.return_value.getheader.return_value='https://169.254.169.254/latest/meta-data/'
        with patch('web.scamcheck.network.PinnedHTTPS',return_value=conn) as factory:
            with self.assertRaises(ValueError):public_json('https://example.org')
            self.assertEqual(factory.call_count,1)

    def test_connection_pins_checked_ip_not_second_dns(self):
        context=Mock()
        with patch('web.scamcheck.network.public_addresses',side_effect=[['93.184.215.14'],['127.0.0.1']]) as dns,patch('socket.create_connection') as connect:
            connection=PinnedHTTPS('example.org',context=context);connection.connect()
            dns.assert_called_once_with('example.org');self.assertEqual(connect.call_args.args[0],('93.184.215.14',443))
            self.assertEqual(context.wrap_socket.call_args.kwargs['server_hostname'],'example.org')

    def test_malformed_tool_result_is_rejected(self):
        for name in ['dns_lookup','tls_certificate_inspect','rdap_lookup','domain_similarity_check','qr_payload_decode']:
            for value in [[],{},'safe',{'status':'unknown'}]:
                with self.subTest(tool=name,value=value),self.assertRaises(ValueError):validate_security_result(name,value)

    def test_unknown_tls_is_valid_but_not_safety(self):
        validate_security_result('tls_certificate_inspect',{'status':'unknown','error_type':'SSLError'})

    def test_wrapped_invalid_json_does_not_trigger_transport_retry(self):
        from web.scamcheck.mcp_bridge import call
        with patch('web.scamcheck.mcp_bridge.require_enabled',return_value=None),patch('web.scamcheck.mcp_bridge.security_connection',return_value={}),patch('web.scamcheck.mcp_bridge.session_call',new=AsyncMock(side_effect=ExceptionGroup('protocol',[ValueError('invalid json')]))):
            result=call(None,[],'dns_lookup',{'domain':'example.org'})
        self.assertEqual(result['status'],'unknown');self.assertEqual(result['retry_count'],0)

    def test_forged_pdf_header_rejected(self):
        with self.assertRaises(ValueError):validate_file('fake.pdf',b'%PDF-1.7\nnot a pdf')

    def test_macro_hidden_in_docx_rejected(self):
        b=BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('word/document.xml','x');z.writestr('word/vbaProject.bin','macro')
        with self.assertRaises(ValueError):validate_file('test.docx',b.getvalue())


class Phase7APITests(TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        override=override_settings(SCAMCHECK_PRIVATE_ROOT=self.temp.name);override.enable();self.addCleanup(override.disable)
        self.owner=User.objects.create_user('phase7-owner');self.other=User.objects.create_user('phase7-other')
        self.case=InvestigationCase.objects.create(owner=self.owner);self.base=f'/api/scamcheck/cases/{self.case.id}/'
        self.client=APIClient();self.login(self.owner)

    def login(self,user):self.client.credentials(HTTP_AUTHORIZATION='Bearer '+str(RefreshToken.for_user(user).access_token))
    def evidence(self,text):return Evidence.objects.create(case=self.case,evidence_type='user_statement',content=text,extraction_method='regression')
    def trace(self):
        profile,_=UserProfile.objects.get_or_create(user=self.owner)
        return TraceRecorder(user=profile,message='Case test IDs only',durable=True)

    def test_wrong_mime_rejected_through_upload(self):
        r=self.client.post(self.base+'artifacts/',{'file':SimpleUploadedFile('x.txt',b'hello',content_type='image/png')})
        self.assertEqual(r.status_code,400);self.assertFalse(self.case.artifacts.exists())

    def test_oversize_rejected_through_upload(self):
        with override_settings(SCAMCHECK_MAX_FILE_BYTES=3):
            r=self.client.post(self.base+'artifacts/',{'file':SimpleUploadedFile('x.txt',b'1234',content_type='text/plain')})
        self.assertEqual(r.status_code,400)

    def test_duplicate_upload_and_private_file(self):
        def upload():return self.client.post(self.base+'artifacts/',{'file':SimpleUploadedFile('x.txt',b'private-fixture',content_type='text/plain')})
        first=upload();second=upload();self.assertEqual(first.status_code,201);self.assertTrue(second.json()['deduplicated'])
        a=self.case.artifacts.get();response=self.client.get(self.base+f'artifacts/{a.id}/content/')
        self.assertEqual(response.status_code,200);self.assertEqual(response['X-Content-Type-Options'],'nosniff');response.close()
        self.assertTrue(controlled_path(a.storage_name).is_file());self.assertNotIn('/media/',a.storage_name)
        j=self.case.jobs.get();trace=Trace.objects.get(trace_id=j.trace_id)
        self.assertTrue(trace.spans.filter(name='artifact_validation',parent_span_id__isnull=False).exists())

    def test_all_case_routes_owner_isolation_real_jwt(self):
        a=Artifact.objects.create(case=self.case,file_hash='a',original_filename='x.txt',storage_name='x.txt',artifact_type='document',mime_type='text/plain')
        controlled_path('x.txt').write_text('private',encoding='utf8')
        self.evidence('private fact');self.case.state={'summary':'private memory'};self.case.save()
        RiskReport.objects.create(case=self.case,revision=0,content={'summary':'private report'})
        j=InvestigationJob.objects.create(case=self.case)
        self.login(self.other)
        for method,url in [('get',self.base),('delete',self.base),('get',self.base+f'artifacts/{a.id}/content/'),('delete',self.base+f'artifacts/{a.id}/'),('post',self.base+'messages/'),('post',self.base+'artifacts/'),('get',f'/api/scamcheck/jobs/{j.id}/'),('post',f'/api/scamcheck/jobs/{j.id}/events/')]:
            with self.subTest(url=url,method=method):self.assertEqual(getattr(self.client,method)(url).status_code,404)

    def test_admin_trace_mcp_enforced(self):
        t=self.trace();t.finish()
        for url in ['/api/observability/traces/',f'/api/observability/traces/{t.trace_id}/','/api/mcp/servers/','/api/mcp/tools/']:
            with self.subTest(url=url):self.assertEqual(self.client.get(url).status_code,403)
        self.owner.is_staff=True;self.owner.save();self.assertEqual(self.client.get(f'/api/observability/traces/{t.trace_id}/').status_code,200)

    def test_file_delete_invalidates_derived_memory_report(self):
        a=Artifact.objects.create(case=self.case,file_hash='a',original_filename='x.txt',storage_name='x.txt',artifact_type='document',mime_type='text/plain')
        controlled_path('x.txt').write_text('private')
        e=self.evidence('extracted secret');e.artifact=a;e.save()
        self.case.state={'summary':'extracted secret'};self.case.save()
        RiskReport.objects.create(case=self.case,revision=0,content={'summary':'extracted secret'})
        CaseMemoryRevision.objects.create(case=self.case,revision=0,after={'secret':'old'})
        j=InvestigationJob.objects.create(case=self.case,status='completed',result={'secret':'extracted secret'},checkpoint={'old':'extracted secret'})
        self.assertEqual(self.client.delete(self.base+f'artifacts/{a.id}/').status_code,204)
        self.case.refresh_from_db();self.assertEqual(self.case.state,{})
        self.assertFalse(self.case.reports.exists());self.assertFalse(self.case.memory_revisions.exists())
        self.assertFalse(controlled_path('x.txt').exists());self.assertFalse(self.case.evidence.exists())
        j.refresh_from_db();self.assertEqual(j.result,{});self.assertEqual(j.checkpoint,{})

    def test_company_correction_retains_history_not_active_fact(self):
        old=self.evidence('公司：甲测试有限公司')
        r=self.client.post(self.base+'messages/',{'content':'更正：公司：乙测试有限公司','correction_evidence_ids':[str(old.id)]},format='json')
        self.assertEqual(r.status_code,202);old.refresh_from_db();self.assertFalse(old.active)
        self.assertEqual(tools.extract_entities(self.case,tools.EmptyArgs())['companies'],['乙测试有限公司'])
        self.assertTrue(CaseMemoryRevision.objects.filter(case=self.case,reason='user_explicit_correction').exists())

    def test_company_phone_fee_discrepancies_are_grounded(self):
        a=self.evidence('公司：甲测试有限公司\n要求先交培训费3000元。\n电话13800138000')
        b=self.evidence('公司：乙测试有限公司\n要求先交培训费5000元。\n电话13900139000')
        conflicts=tools.compare_evidence(self.case,tools.EvidenceArgs())['possible_conflicts']
        self.assertEqual({c['type'] for c in conflicts},{'company_differs','phone_differs','fee_amount_differs'})
        for c in conflicts:self.assertEqual(set(c['evidence_ids']),{str(a.id),str(b.id)})

    def test_jobs_entity_from_material(self):
        self.evidence('岗位：数据分析实习生\n公司：甲测试有限公司')
        self.assertEqual(tools.extract_entities(self.case,tools.EmptyArgs())['jobs'],['数据分析实习生'])

    def test_every_internal_tool_schema_rejects_unknown_parameter(self):
        for name in tools.TOOLS:
            with self.subTest(name=name),self.assertRaises(Exception):tools.execute(self.case,name,{'arbitrary_path':'.env'})

    def test_all_ten_tools_graph_dispatch_spans_and_structured_results(self):
        from web.scamcheck.agent import Investigation
        self.evidence('岗位：数据分析实习生\n要求先交培训费3000元')
        actions=[{'name':n,'arguments':{'query':'招聘培训费'} if n=='search_anti_fraud_knowledge' else {}} for n in tools.TOOLS]
        replies=[AIMessage(content=json.dumps({'actions':actions[i:i+4]})) for i in range(0,10,4)]+[AIMessage(content='{"finish":true}')]
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as app,patch('web.scamcheck.rag.search',return_value={'mode':'test_stub','documents':[]}):
            app.return_value.invoke.side_effect=[{'messages':[r]} for r in replies]
            j=InvestigationJob.objects.create(case=self.case);Investigation(j).run()
        self.assertEqual(set(j.tool_invocations.values_list('name',flat=True)),set(tools.TOOLS))
        self.assertTrue(all(isinstance(i.result,dict) for i in j.tool_invocations.all()))
        self.assertTrue(all(Span.objects.filter(span_id=i.span_id,parent_span_id__isnull=False).exists() for i in j.tool_invocations.all()))

    def test_committed_tool_replay_does_not_execute_twice(self):
        self.evidence('test');j=InvestigationJob.objects.create(case=self.case);trace=self.trace();root=trace.durable_root('root')
        with patch('web.scamcheck.internal_tools.execute',return_value={'actual':1}) as fn:
            first,replay=invoke(j,trace,root.span_id,'extract_entities',{},[])
            second,replay=invoke(j,trace,root.span_id,'extract_entities',{},[])
        fn.assert_called_once();self.assertTrue(replay);self.assertEqual(first,second);self.assertEqual(j.tool_invocations.count(),1)

    def test_failed_tool_is_recorded_unknown_and_span_error(self):
        j=InvestigationJob.objects.create(case=self.case);trace=self.trace();root=trace.durable_root('root')
        with patch('web.scamcheck.internal_tools.execute',side_effect=TimeoutError):
            value,_=invoke(j,trace,root.span_id,'extract_entities',{},[])
        self.assertEqual(value['status'],'unknown');self.assertEqual(j.tool_invocations.get().error,'TimeoutError')
        self.assertEqual(Span.objects.get(span_id=j.tool_invocations.get().span_id).status,'failed')

    def test_mcp_evidence_links_committed_invocation_not_safety(self):
        j=InvestigationJob.objects.create(case=self.case);trace=self.trace();root=trace.durable_root('root')
        with patch('web.scamcheck.mcp_bridge.call',return_value={'protocol_status':'completed','status':'unknown','error':'SSLError','result':{'status':'unknown','error_type':'SSLError'}}):
            invoke(j,trace,root.span_id,'tls_certificate_inspect',{'domain':'example.org'},['example.org'])
        evidence=self.case.evidence.get();self.assertEqual(evidence.invocation_id,j.tool_invocations.get().id)
        self.assertEqual(Span.objects.get(span_id=j.tool_invocations.get().span_id).metadata['server'],'ScamCheck Security')
        self.assertEqual(tools.generate_risk_report(self.case,tools.EmptyArgs())['risk_level'],'unknown')

    def test_span_durable_before_finish_and_finish_idempotent(self):
        trace=self.trace();root=trace.durable_root('root');child=trace.start_span('tool','work');child.parent_span_id=root.span_id
        trace.end_span(child);self.assertEqual(Span.objects.filter(trace=trace.trace).count(),2)
        trace.end_span(root);trace.finish();trace.finish();self.assertEqual(trace.trace.spans.count(),2)

    def test_sensitive_material_not_written_to_trace(self):
        from web.scamcheck.agent import Investigation
        payload='密码:PrivateTest987 验证码:654321 身份证110101199001011234 银行卡6222021234567890123'
        submitted=self.client.post(self.base+'messages/',{'content':payload},format='json')
        j=InvestigationJob.objects.get(pk=submitted.json()['job_id'])
        initial_trace_id=j.trace_id
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as model:
            model.return_value.invoke.return_value={'messages':[AIMessage(content='{"finish":true}')]}
            Investigation(j).run()
        trace=Trace.objects.get(trace_id=j.trace_id)
        self.assertEqual(initial_trace_id,j.trace_id)
        self.assertTrue(trace.spans.filter(name='request_received').exists())
        raw=json.dumps({'trace':trace.input,'output':trace.output,'spans':list(trace.spans.values())},default=str)
        for secret in ['PrivateTest987','654321','110101199001011234','6222021234567890123']:
            self.assertNotIn(secret,raw)

    def test_provisional_report_keeps_real_retrieval_sources(self):
        from web.scamcheck.agent import Investigation
        j=InvestigationJob.objects.create(case=self.case)
        replies=[AIMessage(content='{"actions":[{"name":"search_anti_fraud_knowledge","arguments":{"query":"招聘收费"}}]}'),
                 AIMessage(content='{"needs_input":true,"questions":["招聘来源是哪里？"]}')]
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as model,patch('web.scamcheck.rag.search',return_value={'mode':'test_stub','documents':[{'document_id':'source-id','title':'test','source_url':'https://example.org'}]}):
            model.return_value.invoke.side_effect=[{'messages':[r]} for r in replies]
            Investigation(j).run()
        report=self.case.reports.get().content
        self.assertTrue(report['provisional']);self.assertEqual(report['knowledge_sources'][0]['document_id'],'source-id')

    def test_resume_preserves_root_id_and_prior_spans(self):
        trace=self.trace();root=trace.durable_root('root');child=trace.start_span('tool','complete');child.parent_span_id=root.span_id;trace.end_span(child)
        resumed=TraceRecorder(user=trace.trace.user,message='resume',durable=True,resume_trace_id=trace.trace_id)
        self.assertEqual(resumed.durable_root('root').span_id,root.span_id)
        self.assertTrue(resumed.trace.spans.filter(span_id=child.span_id,status='success').exists())
