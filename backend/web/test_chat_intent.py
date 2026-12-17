from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from langchain_core.messages import AIMessage, AIMessageChunk
from rest_framework.test import APIClient

from web.management.commands.scamcheck_worker import run_one
from web.models.scamcheck import Artifact, Evidence, InvestigationCase, InvestigationJob
from web.scamcheck.chat import ChatInvestigation
from web.scamcheck.link_explanation import link_explanation


class ChatIntentTests(TestCase):
    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        config = override_settings(SCAMCHECK_PRIVATE_ROOT=storage.name)
        config.enable()
        self.addCleanup(config.disable)
        owner = User.objects.create_user(username='intent-test')
        self.case = InvestigationCase.objects.create(owner=owner)
        self.client = APIClient()
        self.client.force_authenticate(owner)

    def submit(self, text):
        receipt = self.client.post(f'/api/scamcheck/cases/{self.case.pk}/turns/',
                                   {'message': text, 'request_id': str(uuid4())}, format='json')
        self.assertEqual(receipt.status_code, 202)
        return InvestigationJob.objects.get(pk=receipt.data['job']['job_id'])

    def add_old_material(self):
        artifact = Artifact.objects.create(
            case=self.case, original_filename='old.pdf', file_hash='older', artifact_type='document',
        )
        return Evidence.objects.create(case=self.case, artifact=artifact, content='培训费 999 元。')

    def test_encoded_short_link_question_returns_local_answer_through_queue(self):
        self.add_old_material()
        question = '多益网络一共有几轮面试？'
        link = 'https://www.xiaohongshu.com/search_result_ai?keyword=' + quote(quote(question)) + '&source=web_explore_feed'
        job = self.submit(link + '这个网址是什么？')
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as planner, \
                patch('web.scamcheck.chat.answer_model') as answer:
            run_one()
            planner.assert_not_called()
            answer.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(job.status, 'completed')
        self.assertEqual(job.result['stop_reason'], 'link_explained')
        self.assertIn('小红书的搜索结果链接', job.response_message.content)
        self.assertIn(question, job.response_message.content)
        self.assertNotIn('999', job.response_message.content)
        self.assertNotIn('证据', job.response_message.content)
        self.assertFalse(job.tool_invocations.exists())

    def test_risk_and_mixed_requests_do_not_take_the_local_explanation_path(self):
        link = 'https://example.com/offer?keyword=marketing'
        for text in (link + '这个链接安全吗？', link + '这个网址是什么？靠谱吗？'):
            self.assertIsNone(link_explanation(text))
        job = self.submit(link + '这个链接安全吗？')
        self.assertEqual(ChatInvestigation(job).explicit_scope(), 'material')

    def test_planner_timeout_keeps_unrelated_question_on_conversation_path(self):
        self.add_old_material()
        job = self.submit('这个 SQL 的 JOIN 用法怎么学？')
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as planner, \
                patch('web.scamcheck.chat.answer_model') as answer:
            planner.return_value.invoke.side_effect = TimeoutError
            answer.return_value.stream.return_value = [AIMessageChunk(content='JOIN 可以按关联字段查询两张表。')]
            run_one()
            context = answer.return_value.stream.call_args.args[0][1].content
        job.refresh_from_db()
        self.assertEqual(job.response_message.content, 'JOIN 可以按关联字段查询两张表。')
        self.assertIn('"evidence":[]', context)
        self.assertFalse(job.tool_invocations.exists())

    def test_planner_conversation_decision_does_not_dispatch_investigation_tools(self):
        self.add_old_material()
        job = self.submit('这个 SQL 的 JOIN 用法怎么学？')
        decision = '{"answer_scope":"conversation","actions":[{"name":"extract_entities","arguments":{}}]}'
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as planner, \
                patch('web.scamcheck.chat.answer_model') as answer:
            planner.return_value.invoke.return_value = {'messages': [AIMessage(content=decision)]}
            answer.return_value.stream.return_value = [AIMessageChunk(content='例如 INNER JOIN。')]
            run_one()
        job.refresh_from_db()
        self.assertEqual(job.response_message.content, '例如 INNER JOIN。')
        self.assertFalse(job.tool_invocations.exists())

    def test_generic_url_exposes_only_destination_and_public_query_fields(self):
        value = link_explanation(
            '解释一下这个链接：https://xiaohongshu.com.evil.example/search_result_ai?q=hello%2520world&token=private'
        )
        self.assertIn('xiaohongshu.com.evil.example', value)
        self.assertNotIn('小红书的搜索结果链接', value)
        self.assertIn('hello world', value)
        self.assertNotIn('private', value)

    def test_concept_question_about_fraud_is_still_a_normal_conversation(self):
        self.add_old_material()
        job = self.submit('什么是钓鱼网站？')
        self.assertEqual(ChatInvestigation(job).explicit_scope(), 'conversation')
