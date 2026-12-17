from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from langchain_core.messages import AIMessageChunk
from rest_framework.test import APIClient

from web.management.commands.scamcheck_worker import run_one
from web.models.scamcheck import InvestigationCase, InvestigationJob
from web.scamcheck.chat import ChatInvestigation
from web.scamcheck.mcp_bridge import SecuritySession


class LatencyTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SCAMCHECK_PRIVATE_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.owner = User.objects.create_user(username='latency-test')
        self.case = InvestigationCase.objects.create(owner=self.owner)
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def submit(self, text):
        response = self.client.post(f'/api/scamcheck/cases/{self.case.pk}/turns/',
                                    {'message': text, 'request_id': str(uuid4())}, format='json')
        self.assertEqual(response.status_code, 202)
        return InvestigationJob.objects.get(pk=response.data['job']['job_id'])

    def test_explicit_domain_tasks_use_one_tool_batch_without_planning(self):
        job = self.submit('检查 https://example.com/offer 的 DNS、TLS 和 RDAP')
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as plan, \
                patch('web.scamcheck.agent.mcp_bridge.discover', return_value=[]) as discover, \
                patch('web.scamcheck.mcp_bridge.call') as tools, \
                patch('web.scamcheck.chat.answer_model') as answer:
            tools.return_value = {'status':'completed','protocol_status':'completed',
                                  'result':{'domain':'example.com'}}
            answer.return_value.stream.return_value = [AIMessageChunk(content='基础记录已查询。')]
            run_one()
        job.refresh_from_db()
        self.assertEqual(job.status, 'completed')
        self.assertEqual(job.result['stop_reason'], 'tools_completed')
        self.assertEqual(list(job.tool_invocations.order_by('started_at').values_list('name', flat=True)),
                         ['dns_lookup','tls_certificate_inspect','rdap_lookup'])
        plan.assert_not_called()
        discover.assert_called_once()
        self.assertTrue(all(call.kwargs['session'] is discover.call_args.kwargs['session']
                            for call in tools.call_args_list))

    def test_domain_fast_path_requires_explicit_request_current_grant_and_public_url(self):
        inputs = (
            '检查 https://example.com 的 DNS',
            '检查 https://example.com 的 DNS，但不要查 TLS',
            '检查 https://example.com:8070 的 DNS',
            'DNS 是什么？',
        )
        for text in inputs:
            with self.subTest(text=text):
                message = self.case.messages.create(role='user', content=text)
                job = InvestigationJob.objects.create(case=self.case, message=message)
                agent = object.__new__(ChatInvestigation)
                agent.job = job
                self.assertEqual(agent.requested_domain_checks({'domains': []}), [])
                checks = agent.requested_domain_checks({'domains': ['example.com']})
                self.assertEqual(bool(checks), text == inputs[0])

    def test_planner_timeout_does_not_replan_after_local_fallback(self):
        job = self.submit('对方让我交培训费，有风险吗？')
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as model, \
                patch('web.scamcheck.chat.answer_model') as answer:
            model.return_value.invoke.side_effect = TimeoutError
            answer.return_value.stream.return_value = [AIMessageChunk(content='可以先核对收费。')]
            run_one()
        model.return_value.invoke.assert_called_once()
        job.refresh_from_db()
        self.assertEqual(job.result['stop_reason'], 'tools_completed')
        self.assertEqual(list(job.tool_invocations.values_list('name', flat=True)), ['evaluate_risk_signals'])

    def test_idle_worker_checks_queue_without_writing(self):
        with CaptureQueriesContext(connection) as queries:
            self.assertFalse(run_one())
        self.assertTrue(queries.captured_queries)
        self.assertTrue(all(item['sql'].startswith('SELECT') for item in queries.captured_queries))

    def test_security_session_reuses_schema_and_reopens_on_scope_change(self):
        first = SimpleNamespace(pk='first')
        second = SimpleNamespace(pk='second')
        tool = SimpleNamespace(name='dns_lookup',description='DNS',inputSchema={})
        session = SimpleNamespace(initialize=AsyncMock(), list_tools=AsyncMock(return_value=SimpleNamespace(tools=[tool])))

        @asynccontextmanager
        async def connect(_):
            yield session

        instance = SecuritySession()
        try:
            with patch('web.scamcheck.mcp_bridge.security_connection', return_value={}) as build, \
                    patch('web.scamcheck.mcp_bridge.create_session', side_effect=connect), \
                    patch('web.scamcheck.mcp_bridge.call_session_tool', new=AsyncMock(return_value={'ok':True})):
                instance.request(first, ['example.com'], None, {}, 3)
                instance.request(first, ['example.com'], 'dns_lookup', {}, 3)
                self.assertEqual(build.call_count,1)
                instance.request(second, ['example.org'], 'dns_lookup', {}, 3)
                self.assertEqual(build.call_count,2)
                self.assertEqual(session.list_tools.await_count,2)
        finally:
            instance.close()
