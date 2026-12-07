"""Unit/regression checks, explicitly separate from the live public pilot."""
from pathlib import Path
import os
import sys
import tempfile
from unittest.mock import patch

from django.test import SimpleTestCase,TestCase,override_settings
from django.contrib.auth.models import User
from langchain_core.messages import AIMessage,AIMessageChunk
from rest_framework.test import APIClient

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from benchmarks.phish360_v1.data import choose,clean_html,url_features
from benchmarks.phish360_v1.metrics import score,parse_prediction
from web.scamcheck.mcp_bridge import call
from web.models.scamcheck import InvestigationCase,InvestigationJob
from web.models.observability import Span
from web.scamcheck.chat import ChatInvestigation


class Phish360MetricTests(SimpleTestCase):
    def test_three_column_confusion_matrix_and_unknown_denominators(self):
        rows=[{'gold':g,'prediction':p} for g,p in [
            ('phishing','phishing'),('phishing','legitimate'),('phishing','unknown'),
            ('legitimate','phishing'),('legitimate','legitimate'),('legitimate','unknown')]]
        m=score(rows)
        self.assertEqual((m['TP'],m['FP'],m['TN'],m['FN']),(1,1,1,1))
        self.assertAlmostEqual(m['accuracy']['value'],1/3)
        self.assertAlmostEqual(m['precision']['value'],1/2)
        self.assertAlmostEqual(m['recall']['value'],1/3)
        self.assertAlmostEqual(m['f1']['value'],2/5)
        self.assertAlmostEqual(m['macro_f1'],2/5)
        self.assertAlmostEqual(m['coverage']['value'],2/3)
        self.assertAlmostEqual(m['false_negative_rate_explicit']['value'],1/3)
        self.assertAlmostEqual(m['phishing_miss_or_abstain_rate']['value'],2/3)

    def test_all_unknown_is_not_success_or_legal(self):
        m=score([{'gold':g,'prediction':'unknown'} for g in ['phishing','legitimate']])
        self.assertEqual(m['accuracy']['value'],0)
        self.assertEqual(m['coverage']['value'],0)
        self.assertIsNone(m['precision']['value'])
        self.assertEqual(m['macro_f1'],0)
        self.assertIsNone(m['selective_accuracy']['value'])
        self.assertEqual(m['TN'],0)

    def test_only_explicit_structured_prediction_is_parsed(self):
        self.assertEqual(parse_prediction('This is phishing, perhaps legitimate')['prediction'],'unknown')
        self.assertFalse(parse_prediction('```json\n{"prediction":"safe"}\n```')['format_valid'])
        self.assertEqual(parse_prediction('依据[证据:abc]\n```json\n{"prediction":"phishing"}\n```')['prediction'],'phishing')

    def test_invalid_gold_is_not_relabelled(self):
        with self.assertRaises(ValueError):score([{'gold':'safe','prediction':'legitimate'}])

    def test_fixed_selection_is_balanced_and_uses_only_test(self):
        rows=[{'source_id':str(i),'label':label,'split':split} for label in ['phishing','legitimate'] for split in ['trainval','test'] for i in range(12)]
        first=choose(rows);self.assertEqual(first,choose(list(reversed(rows))))
        self.assertEqual(len(first),10)
        self.assertTrue(all(r['split']=='test' for r in first))
        self.assertEqual(sum(r['label']=='phishing' for r in first),5)
        for count in [1,11,100]:
            with self.assertRaises(ValueError):choose(rows,count)

    def test_offline_html_does_not_fetch_and_omits_executable_content(self):
        raw='<html><title>Login</title><script>fetch("https://evil.invalid")</script><style>secret CSS</style><form action="/submit"><input type="password" name="pw" value="SECRET"><p>Sign in</p></form><a href="https://static.invalid/x">Contact</a></html>'
        clean=clean_html(raw,'https://original.invalid/login')
        self.assertNotIn('fetch',clean['visible_text'])
        self.assertNotIn('secret CSS',clean['visible_text'])
        self.assertNotIn('SECRET',str(clean))
        self.assertEqual(clean['forms'][0]['action_resolved'],'https://original.invalid/submit')
        self.assertEqual(clean['inputs'][0]['type'],'password')

    def test_url_features_are_lexical_only(self):
        with patch('socket.getaddrinfo',side_effect=AssertionError('No DNS allowed')):
            features=url_features('https://unknown.invalid/a?x=1&y=2\n')
        self.assertEqual(features['hostname'],'unknown.invalid')
        self.assertEqual(features['query_parameter_count'],2)

    def test_network_mcp_methods_are_blocked_without_dispatch(self):
        with patch.dict(os.environ,{'SCAMCHECK_NETWORK_MODE':'offline'}),patch('web.scamcheck.mcp_bridge.session_call') as dispatch:
            for name in ['dns_lookup','tls_certificate_inspect','rdap_lookup']:
                result=call(None,['example.invalid'],name,{'domain':'example.invalid'})
                self.assertEqual(result['protocol_status'],'blocked_by_policy')
                self.assertEqual(result['status'],'unknown')
            dispatch.assert_not_called()

    def test_server_blocks_network_even_if_client_bypasses_bridge(self):
        from mcp_servers.scamcheck_security import server
        with patch.dict(os.environ,{'SCAMCHECK_NETWORK_MODE':'offline','SCAMCHECK_ALLOWED_DOMAINS':'["example.invalid"]'}),patch.object(server,'public_addresses',side_effect=AssertionError('Network forbidden')),patch.object(server,'public_json',side_effect=AssertionError('HTTP forbidden')):
            for fn in [server.dns_lookup,server.tls_certificate_inspect,server.rdap_lookup]:
                self.assertEqual(fn('example.invalid')['error_type'],'offline_policy')
            self.assertEqual(server.domain_similarity_check('example.invalid','example')['verification_status'],'clue_only')


class Phish360TraceUsageTests(TestCase):
    def test_real_graph_records_provider_usage_on_planner_and_answer_spans(self):
        import uuid
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        with override_settings(SCAMCHECK_PRIVATE_ROOT=temp.name):
            user=User.objects.create_user('trace-usage-unit')
            case=InvestigationCase.objects.create(owner=user)
            client=APIClient();client.force_authenticate(user)
            # A task needing planning; greetings now correctly bypass the planner.
            r=client.post(f'/api/scamcheck/cases/{case.id}/turns/',{'message':'请核验材料中的收费要求','request_id':str(uuid.uuid4())})
            job=InvestigationJob.objects.get(pk=r.data['job']['job_id'])
            with patch('web.scamcheck.agent.MemoryGraph.create_app') as plan,patch('web.scamcheck.chat.answer_model') as answer:
                plan.return_value.invoke.return_value={'messages':[AIMessage(content='{"finish":true}',usage_metadata={'input_tokens':31,'output_tokens':7,'total_tokens':38})]}
                answer.return_value.stream.return_value=[AIMessageChunk(content='你好'),AIMessageChunk(content='',usage_metadata={'input_tokens':41,'output_tokens':9,'total_tokens':50})]
                ChatInvestigation(job).run()
            usage={s.name:(s.input_tokens,s.output_tokens) for s in Span.objects.filter(trace__trace_id=job.trace_id,span_type='llm')}
            self.assertEqual(usage['llm_reasoning'],(31,7))
            self.assertEqual(usage['chat_answer_stream'],(41,9))


class Phish360RelayUnitTests(SimpleTestCase):
    def test_cached_provider_bytes_replay_without_an_upstream_request(self):
        # A unit fixture, NOT a pilot model response or live experiment result.
        import hashlib,json,requests
        from benchmarks.phish360_v1.relay import ProviderRelay
        with tempfile.TemporaryDirectory() as directory:
            relay=ProviderRelay('https://must-not-be-contacted.invalid/v1',directory)
            relay.sample='unit-fixture'
            body={'model':'qwen-plus','messages':[{'role':'user','content':'unit input'}]}
            key=hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            root=Path(directory)/'cache';root.mkdir()
            (root/(key+'.bin')).write_bytes(b'{"unit_fixture":true}')
            (root/(key+'.json')).write_text(json.dumps({'status':200,'content_type':'application/json','usage':{'prompt_tokens':1,'completion_tokens':1}}),encoding='utf8')
            with relay.serve() as endpoint:
                r=requests.post(endpoint+'/chat/completions',json=body,timeout=5)
                self.assertEqual(r.json(),{'unit_fixture':True})
            self.assertEqual(relay.calls,0)
            self.assertTrue(relay.records[0]['cache_hit'])

    def test_wrong_model_is_rejected_before_upstream_dispatch(self):
        import requests
        from benchmarks.phish360_v1.relay import ProviderRelay
        with tempfile.TemporaryDirectory() as directory:
            relay=ProviderRelay('https://must-not-be-contacted.invalid/v1',directory);relay.sample='unit-fixture'
            with relay.serve() as endpoint:
                r=requests.post(endpoint+'/chat/completions',json={'model':'other-model'},timeout=5)
                self.assertEqual(r.status_code,403)
            self.assertEqual(relay.calls,0)
