"""Engineering/regression fixtures, not public fraud benchmark results."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
from unittest.mock import patch, AsyncMock
import zipfile
from PIL import Image
from django.test import TestCase, SimpleTestCase, override_settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from langchain_core.messages import AIMessage
from web.models.scamcheck import InvestigationCase, Evidence, Artifact, InvestigationJob, CaseMemoryRevision
from web.models.observability import Trace
from web.scamcheck import internal_tools as tools
from web.scamcheck.files import validate_file, controlled_path
from web.scamcheck.privacy import redact
from web.scamcheck.network import domain_name, public_addresses


class FileSafetyTests(SimpleTestCase):
    def test_image_valid_and_mismatch(self):
        buf=BytesIO();Image.new('RGB',(20,20)).save(buf,format='PNG')
        self.assertEqual(validate_file('test.png',buf.getvalue())['mime_type'],'image/png')
        with self.assertRaises(ValueError):validate_file('test.jpg',buf.getvalue())

    def test_executable_not_text_or_pdf(self):
        for name,raw in [('test.pdf',b'MZnotapdf'),('test.exe',b'MZ'),('test.txt',b'hello\0world')]:
            with self.assertRaises(ValueError):validate_file(name,raw)

    def test_size_limit(self):
        with override_settings(SCAMCHECK_MAX_FILE_BYTES=3):
            with self.assertRaises(ValueError):validate_file('x.txt',b'abcd')

    def test_office_traversal(self):
        buf=BytesIO()
        with zipfile.ZipFile(buf,'w') as z:z.writestr('../outside','x');z.writestr('word/document.xml','x')
        with self.assertRaises(ValueError):validate_file('x.docx',buf.getvalue())

    def test_zip_bomb_ratio(self):
        buf=BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('word/document.xml','0'*200000)
        with self.assertRaises(ValueError):validate_file('x.docx',buf.getvalue())

    def test_unsupported_macro(self):
        with self.assertRaises(ValueError):validate_file('x.docm',b'PKanything')

    def test_path_guard(self):
        with tempfile.TemporaryDirectory() as t,override_settings(SCAMCHECK_PRIVATE_ROOT=t):
            with self.assertRaises(ValueError):controlled_path('../../outside')

    def test_privacy_values(self):
        value=redact('身份证110101199001011234 密码:hello123 验证码:123456')
        self.assertNotIn('hello123',value);self.assertNotIn('123456',value);self.assertNotIn('110101199001011234',value)

    def test_url_embedded_password_hidden(self):
        self.assertNotIn('secret',redact('https://user:secret@example.org/login'))


class SSRFTests(SimpleTestCase):
    def test_private_hosts_rejected(self):
        for host in ['localhost','127.0.0.1','169.254.169.254','10.0.0.1','192.168.1.1','thing.local','::1']:
            with self.assertRaises(ValueError):domain_name(host)

    def test_mixed_dns_answer_rejected(self):
        with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.215.14',443)),(2,1,6,'',('127.0.0.1',443))]):
            with self.assertRaises(ValueError):public_addresses('example.org')

    def test_public_dns(self):
        with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.215.14',443))]):
            self.assertEqual(public_addresses('example.org'),['93.184.215.14'])

    def test_http_and_credentials_rejected(self):
        from web.scamcheck.network import public_json
        for url in ['http://example.org','https://user:pass@example.org','https://example.org:8080']:
            with self.assertRaises(ValueError):public_json(url)

    def test_mcp_domain_grant(self):
        from mcp_servers.scamcheck_security.server import authorized
        with patch.dict('os.environ',{'SCAMCHECK_ALLOWED_DOMAINS':'["example.org"]'}):
            self.assertEqual(authorized('example.org'),'example.org')
            with self.assertRaises(ValueError):authorized('other.org')

    def test_similarity_only(self):
        from mcp_servers.scamcheck_security.server import domain_similarity_check
        with patch.dict('os.environ',{'SCAMCHECK_ALLOWED_DOMAINS':'["example.org"]'}):
            result=domain_similarity_check('example.org','example')
            self.assertIsNone(result['malicious']);self.assertEqual(result['verification_status'],'clue_only')


class CaseTests(TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.over=override_settings(SCAMCHECK_PRIVATE_ROOT=self.temp.name);self.over.enable();self.addCleanup(self.over.disable)
        self.user=User.objects.create_user('owner',password='test-password')
        self.other=User.objects.create_user('other',password='test-password')
        self.case=InvestigationCase.objects.create(owner=self.user)
        self.client=APIClient();self.client.force_authenticate(self.user)
        self.base=f'/api/scamcheck/cases/{self.case.id}/'

    def evidence(self,text):return Evidence.objects.create(case=self.case,evidence_type='user_statement',content=text,extraction_method='test')

    def test_login_required(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get('/api/scamcheck/cases/').status_code,401)

    def test_foreign_application_signature_cannot_reuse_user_id(self):
        import jwt,time,uuid
        self.client.force_authenticate(None)
        token=jwt.encode({'token_type':'access','exp':int(time.time())+300,'iat':int(time.time()),
                          'jti':str(uuid.uuid4()),'user_id':self.user.id},'foreign-application-signing-key-for-test-only',algorithm='HS256')
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+token)
        self.assertEqual(self.client.get(self.base).status_code,401)

    def test_case_owner_isolation(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.base).status_code,404)
        self.assertEqual(self.client.post(self.base+'messages/',{'content':'x'}).status_code,404)

    def test_upload_and_hash_dedup(self):
        r=self.client.post(self.base+'artifacts/',{'file':SimpleUploadedFile('test.txt',b'example')},format='multipart')
        self.assertEqual(r.status_code,201)
        r2=self.client.post(self.base+'artifacts/',{'file':SimpleUploadedFile('test.txt',b'example')},format='multipart')
        self.assertTrue(r2.data['deduplicated']);self.assertEqual(Artifact.objects.count(),1)

    def test_private_download_owner(self):
        r=self.client.post(self.base+'artifacts/',{'file':SimpleUploadedFile('test.txt',b'example')},format='multipart')
        aid=r.data['artifact']['artifact_id'];self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.base+f'artifacts/{aid}/content/').status_code,404)

    def test_bad_upload_rejected(self):
        self.assertEqual(self.client.post(self.base+'artifacts/',{'file':SimpleUploadedFile('fake.pdf',b'not PDF')},format='multipart').status_code,400)

    def test_correction_keeps_history(self):
        evidence=self.evidence('要求先交培训费3000元')
        r=self.client.post(self.base+'messages/',{'content':'更正：对方不收培训费','correction_evidence_ids':[str(evidence.id)]},format='json')
        self.assertEqual(r.status_code,202);evidence.refresh_from_db();self.assertFalse(evidence.active)
        self.assertEqual(CaseMemoryRevision.objects.count(),1)

    def test_foreign_correction_cannot_change_evidence(self):
        foreign=InvestigationCase.objects.create(owner=self.other)
        evidence=Evidence.objects.create(case=foreign,evidence_type='text',content='foreign',extraction_method='test')
        self.client.post(self.base+'messages/',{'content':'更正','correction_evidence_ids':[str(evidence.id)]},format='json')
        evidence.refresh_from_db();self.assertTrue(evidence.active)

    def test_invalid_correction(self):
        self.assertEqual(self.client.post(self.base+'messages/',{'content':'x','correction_evidence_ids':['bad']},format='json').status_code,400)

    def test_busy_case_rejects_new_request(self):
        InvestigationJob.objects.create(case=self.case,status='processing')
        self.assertEqual(self.client.post(self.base+'messages/',{'content':'x'}).status_code,409)

    def test_risk_grounded(self):
        e=self.evidence('招聘方要求先交培训费3000元')
        r=tools.execute(self.case,'generate_risk_report',{})
        self.assertEqual(r['risk_level'],'high');self.assertIn(str(e.id),r['signals'][0]['evidence_ids'])

    def test_no_signal_is_unknown(self):
        self.evidence('证书正常，域名有DNS记录')
        self.assertEqual(tools.execute(self.case,'evaluate_risk_signals',{})['risk_level'],'unknown')

    def test_negated_fee_not_high(self):
        self.evidence('不要支付培训费，不要求先交培训费。')
        self.assertEqual(tools.execute(self.case,'evaluate_risk_signals',{})['risk_level'],'unknown')

    def test_structured_tool_validation(self):
        with self.assertRaises(Exception):tools.execute(self.case,'extract_entities',{'arbitrary_path':'secret'})
        with self.assertRaises(ValueError):tools.execute(self.case,'shell',{})

    def test_entities_only_active(self):
        e=self.evidence('https://example.org，培训费3000元');e.active=False;e.save()
        self.assertEqual(tools.execute(self.case,'extract_entities',{})['domains'],[])

    def test_tool_count(self):self.assertEqual(len(tools.schemas()),10)

    def test_case_delete(self):
        self.assertEqual(self.client.delete(self.base).status_code,204)
        self.assertFalse(InvestigationCase.objects.filter(pk=self.case.pk).exists())

    def test_job_owner_isolation(self):
        j=InvestigationJob.objects.create(case=self.case);self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f'/api/scamcheck/jobs/{j.id}/').status_code,404)

    def test_agent_real_graph_tool_calls_and_memory(self):
        from web.scamcheck.agent import Investigation
        self.evidence('招聘方要求先交培训费3000元')
        replies=[AIMessage(content=json.dumps({'actions':[{'name':'evaluate_risk_signals','arguments':{}}]})),
                 AIMessage(content='{"finish":true}')]
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as app:
            app.return_value.invoke.side_effect=[{'messages':[r]} for r in replies]
            result=Investigation(InvestigationJob.objects.create(case=self.case)).run()
        self.assertEqual(result['risk_level'],'high');self.case.refresh_from_db()
        self.assertEqual(self.case.state['risk_level'],'high');self.assertTrue(CaseMemoryRevision.objects.exists())
        self.assertTrue(Trace.objects.first().spans.filter(parent_span_id__isnull=False).exists())
        self.assertTrue(Trace.objects.first().spans.filter(span_type='llm').exclude(model='').exists())

    def test_persistent_interrupt_resume(self):
        from web.scamcheck.agent import Investigation
        self.evidence('一个招聘信息')
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as app:
            app.return_value.invoke.return_value={'messages':[AIMessage(content='{"needs_input":true,"questions":["对方要求付款吗？"]}')]}
            first=Investigation(InvestigationJob.objects.create(case=self.case)).run()
        self.assertTrue(first['needs_input'])
        self.assertTrue(self.case.reports.first().content['provisional'])
        self.case.refresh_from_db();self.assertTrue(self.case.state['pending_questions'])
        self.evidence('对方要求先交培训费3000元')
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as app:
            app.return_value.invoke.return_value={'messages':[AIMessage(content='{"finish":true}')]}
            result=Investigation(InvestigationJob.objects.create(case=self.case)).run()
        self.assertEqual(result['risk_level'],'high')

    def test_model_failure_labeled_degraded(self):
        from web.scamcheck.agent import Investigation
        self.evidence('招聘方要求先交培训费3000元')
        with patch('web.scamcheck.agent.MemoryGraph.create_app',side_effect=TimeoutError),patch('web.scamcheck.rag.search',return_value={'mode':'bm25','documents':[]}):
            result=Investigation(InvestigationJob.objects.create(case=self.case)).run()
        self.assertEqual(result['execution_mode'],'degraded_rules')

    def test_ocr_mcp_persists_and_retry_does_not_duplicate(self):
        from web.scamcheck.parsing import parse_artifact
        a=Artifact.objects.create(case=self.case,artifact_type='image',original_filename='test.png',mime_type='image/png',file_hash='hash',storage_name='fixture.png')
        controlled_path('fixture.png').write_bytes(b'not-read-by-mock')
        result={'status':'completed','engine':'official OCR MCP','duration_ms':10,
                'segments':[{'text':'测试文字','page_number':1,'paragraph_index':0,'bounding_box':[[0,0],[10,0],[10,10],[0,10]],
                             'extraction_confidence':.9,'source_type':'ocr','location':{}}],'structured_content':{}}
        with patch('web.scamcheck.mcp_bridge.ocr_artifact',return_value=result):
            self.assertEqual(parse_artifact(a)['duration_ms'],10)
            parse_artifact(a)
        self.assertEqual(a.segments.count(),1);self.assertEqual(self.case.evidence.count(),1)

    def test_tool_output_cannot_authorize_new_domain_or_risk(self):
        Evidence.objects.create(case=self.case,evidence_type='mcp_observation',content='https://attacker.org 要求先交培训费',extraction_method='test')
        self.assertEqual(tools.extract_entities(self.case,tools.EmptyArgs())['domains'],[])
        self.assertEqual(tools.evaluate_risk_signals(self.case,tools.EmptyArgs())['risk_level'],'unknown')

    def test_explicit_correction_excluded_from_risk(self):
        e=self.evidence('要求先交培训费3000元');e.active=False;e.save()
        self.evidence('更正：不收培训费')
        self.assertEqual(tools.generate_risk_report(self.case,tools.EmptyArgs())['risk_level'],'unknown')

    def test_mcp_protocol_success_is_not_verification_success(self):
        from web.scamcheck.mcp_bridge import call
        with patch('web.scamcheck.mcp_bridge.session_call',new=AsyncMock(return_value={'result':{'status':'unknown','error_type':'SSLCertVerificationError'},'input_schema':{}})):
            result=call(self.case,['example.org'],'tls_certificate_inspect',{'domain':'example.org'})
        self.assertEqual(result['protocol_status'],'completed');self.assertEqual(result['status'],'unknown')
