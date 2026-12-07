import json
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils.timezone import now
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field
from rest_framework.test import APIClient

from web.models.observability import Span, Trace
from web.models.practice import PracticeAttempt
from web.views.practice.questions import QUESTIONS


class PracticeTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('practice-student')
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.question = QUESTIONS['fusion']
        self.payload = {
            'request_id': str(uuid.uuid4()),
            'question_key': 'fusion',
            'question': self.question.first,
            'answer': '根据每路排名计算贡献。',
        }

    def send_answer(self, payload=None):
        response = self.client.post(
            '/api/practice/attempts/', self.payload if payload is None else payload,
            format='json', HTTP_ACCEPT='text/event-stream, application/json',
        )
        if response.status_code == 200:
            self.assertIn('text/event-stream', response['Content-Type'])
            events = b''.join(response.streaming_content).decode()
            self.assertIn('data: [DONE]', events)
            return events
        return response

    def get_fusion(self):
        questions = self.client.get('/api/practice/questions/').json()['questions']
        return next(question for question in questions if question['key'] == 'fusion')

    @patch('web.views.practice.views.MemoryGraph.create_app')
    def test_repeat_submission_reuses_grade_and_second_attempt_is_compared(self, create_app):
        grader = create_app.return_value
        grader.invoke.side_effect = [
            {'messages': [AIMessage(json.dumps({
                '1': '根据每路排名', '2': None, '3': None,
            }, ensure_ascii=False))]},
            {'messages': [AIMessage(json.dumps({
                '1': '根据排名', '2': '1/(k+排名)', '3': '合并后排序',
            }, ensure_ascii=False))]},
        ]

        self.assertIn('"graded"', self.send_answer())
        self.assertIn('"graded"', self.send_answer())
        self.assertEqual(grader.invoke.call_count, 1)
        first = self.get_fusion()
        self.assertEqual(first['prompt'], self.question.retry)
        self.assertEqual(first['graded'][0]['result']['2'], None)
        self.assertIn('"graded"', self.send_answer({
            **self.payload, 'request_id': str(uuid.uuid4()), 'question': first['prompt'],
            'answer': '根据排名算 1/(k+排名)，合并后排序。',
        }))

        fusion = self.get_fusion()
        self.assertEqual(len(fusion['graded']), 2)
        self.assertEqual(fusion['graded'][0]['result']['3'], '合并后排序')
        self.assertEqual(fusion['graded'][1]['answer'], self.payload['answer'])

        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        stats = self.client.get('/api/practice/stats/').json()
        self.assertEqual(
            [stats[key] for key in ('users', 'returned_users', 'attempts', 'recovered_points')],
            [1, 1, 2, 2],
        )

    @patch('web.views.practice.views.MemoryGraph.create_app')
    def test_failed_scoring_preserves_answer_and_rejects_fabricated_quotes(self, create_app):
        create_app.return_value.invoke.side_effect = [
            TimeoutError,
            {'messages': [AIMessage('{"1":"编造的原文","2":null,"3":null}')]},
            {'messages': [AIMessage('{"1":"根据每路排名","2":null,"3":null}')]},
        ]
        self.assertIn('"failed"', self.send_answer())
        attempt = self.get_fusion()['latest']
        self.assertEqual(attempt['answer'], self.payload['answer'])
        self.assertTrue(attempt['can_retry'])
        self.assertIn('"failed"', self.send_answer())
        self.assertEqual(self.get_fusion()['graded'], [])
        self.assertIn('"graded"', self.send_answer())
        self.assertEqual(PracticeAttempt.objects.count(), 1)

    @patch('web.views.practice.views.grade_answer', return_value={'1': None, '2': None, '3': None})
    def test_stalled_request_can_be_reclaimed_without_a_second_record(self, grade_answer):
        attempt = PracticeAttempt.objects.create(
            user=self.user, request_id=self.payload['request_id'], question_key='fusion',
            question_text=self.question.first, answer=self.payload['answer'],
            updated_at=now() - timedelta(minutes=5),
        )
        self.assertTrue(self.get_fusion()['latest']['can_retry'])
        self.assertIn('"graded"', self.send_answer())
        grade_answer.assert_called_once()
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, PracticeAttempt.Status.GRADED)
        self.assertEqual(PracticeAttempt.objects.count(), 1)

    @patch('web.views.practice.views.grade_answer')
    def test_attempt_data_is_private_and_prompt_must_match_the_saved_submission(self, grade_answer):
        PracticeAttempt.objects.create(
            user=self.user, request_id=self.payload['request_id'], question_key='fusion',
            question_text=self.question.first, answer=self.payload['answer'],
        )
        self.assertIn('"processing"', self.send_answer())
        conflict = self.send_answer({**self.payload, 'question': self.question.retry})
        self.assertEqual(conflict.status_code, 409)
        grade_answer.assert_not_called()

        other = get_user_model().objects.create_user('another-student')
        self.client.force_authenticate(other)
        self.assertIsNone(self.get_fusion()['latest'])
        self.assertEqual(self.client.get('/api/practice/stats/').status_code, 403)

        self.client.force_authenticate(user=None)
        self.assertIn(self.client.get('/api/practice/questions/').status_code, (401, 403))

    @patch('web.views.practice.views.grade_answer', return_value={'1': '失败后继续'})
    def test_personal_question_can_only_be_practiced_by_its_owner(self, grade_answer):
        saved = self.client.post('/api/practice/questions/', {
            'title': '我的 MCP 错题',
            'prompt': '工具调用超时后怎么处理？',
            'points': ['需要明确告诉用户失败后如何降级。'],
        }, format='json')
        self.assertEqual(saved.status_code, 201)
        key = saved.json()['key']
        response = self.client.get('/api/practice/questions/')
        card = next(item for item in response.json()['questions'] if item['key'] == key)
        payload = {
            'request_id': str(uuid.uuid4()), 'question_key': key, 'question': card['prompt'],
            'answer': '失败后继续文字回答，说明天气暂不可查。',
        }
        self.assertIn('"graded"', self.send_answer(payload))
        grade_answer.assert_called_once()
        self.client.force_authenticate(get_user_model().objects.create_user('other-card-owner'))
        self.assertNotIn(key, [item['key'] for item in self.client.get('/api/practice/questions/').json()['questions']])
        self.assertEqual(self.send_answer(payload).status_code, 404)


class ScriptedReviewModel(BaseChatModel):
    replies: list[AIMessage]
    seen: list[list[BaseMessage]] = Field(default_factory=list)

    @property
    def _llm_type(self):
        return 'scripted-review'

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=self.replies.pop(0))])


class PracticeDiscussionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('tutor-student')
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.attempt = PracticeAttempt.objects.create(
            user=self.user, request_id=uuid.uuid4(), question_key='fusion',
            question_text=QUESTIONS['fusion'].first, answer='融合要看各路名次。',
            status=PracticeAttempt.Status.GRADED,
            result={'1': '看各路名次', '2': None, '3': None},
        )
        self.url = f'/api/practice/attempts/{self.attempt.request_id}/discussion/'
        self.payload = {'request_id': str(uuid.uuid4()), 'message': '为什么按名次算？'}

    def send_turn(self, payload=None):
        response = self.client.post(
            self.url, self.payload if payload is None else payload, format='json',
            HTTP_ACCEPT='text/event-stream, application/json',
        )
        self.assertEqual(response.status_code, 200)
        chunks = b''.join(response.streaming_content).decode().splitlines()
        self.assertIn('data: [DONE]', chunks)
        return [json.loads(line[6:]) for line in chunks if line.startswith('data: {')]

    def test_real_mcp_tools_feed_model_and_trace_records_each_hop(self):
        model = ScriptedReviewModel(replies=[
            AIMessage(content='', tool_calls=[
                {'name': 'get_review_feedback', 'args': {}, 'id': 'feedback'},
                {'name': 'search_interview_notes', 'args': {'query': 'RRF 排名融合'}, 'id': 'notes'},
            ]),
            AIMessage(content='使用排名融合 [RRF-01] [UNKNOWN-99]。'),
        ])
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        with patch('web.views.friend.message.chat.graph.ChatOpenAI', return_value=model) as create:
            events = self.send_turn()
            self.assertEqual(self.send_turn()[0]['content'], '使用排名融合 [RRF-01] 。')
        create.assert_called_once()

        outputs = {
            message.name: json.loads(message.content)
            for message in model.seen[-1] if isinstance(message, ToolMessage)
        }
        self.assertEqual(outputs['get_review_feedback']['原回答'], self.attempt.answer)
        self.assertEqual(outputs['search_interview_notes']['references'][0]['id'], 'RRF-01')
        self.assertEqual(events[-1]['sources'][0]['transport'], 'mcp')
        self.assertNotIn('[UNKNOWN-99]', events[-1]['content'])

        saved = self.client.get(self.url).json()['turns'][0]
        trace = Trace.objects.get(trace_id=saved['trace_id'])
        self.assertEqual(trace.practice_attempt, self.attempt)
        self.assertEqual(trace.status, Trace.Status.SUCCESS)
        self.assertIsNone(trace.friend_id)
        self.assertEqual(trace.spans.filter(span_type=Span.SpanType.LLM).count(), 2)
        self.assertTrue(trace.spans.filter(span_type=Span.SpanType.MCP, status=Span.Status.SUCCESS).exists())
        self.assertTrue(trace.spans.filter(span_type=Span.SpanType.RETRIEVAL).exists())
        detail = self.client.get(f'/api/observability/traces/{trace.trace_id}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['trace']['character'], '错题复盘')

        other = get_user_model().objects.create_user('unrelated-tutor-student')
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, self.payload, format='json').status_code, 404)

    @patch('web.views.practice.discussion.run_review_agent')
    def test_tutor_receives_past_dialogue_and_current_missed_points(self, run_agent):
        run_agent.side_effect = [('按名次换算。', []), ('试试用两个文档计算。', [])]
        self.send_turn()
        last_attempt = PracticeAttempt.objects.create(
            user=self.user, request_id=uuid.uuid4(), question_key='fusion',
            question_text=QUESTIONS['fusion'].retry, answer='再练了一次。',
            status=PracticeAttempt.Status.GRADED, result={'1': None, '2': None, '3': None},
        )
        self.url = f'/api/practice/attempts/{last_attempt.request_id}/discussion/'
        self.send_turn({'request_id': str(uuid.uuid4()), 'message': '举个例子。'})
        messages, feedback, _ = run_agent.call_args.args
        self.assertEqual(feedback['原回答'], last_attempt.answer)
        self.assertFalse(feedback['参考与评分'][1]['覆盖'])
        self.assertEqual([message.content for message in messages[2:]], [
            self.payload['message'], '按名次换算。', '举个例子。',
        ])
        self.assertEqual(len(self.client.get(self.url).json()['turns']), 2)

    @patch('web.views.practice.discussion.run_review_agent')
    def test_agent_failure_preserves_question_and_records_a_failed_trace(self, run_agent):
        run_agent.side_effect = [TimeoutError, ('完整讲解', [])]
        self.assertIn('error', self.send_turn()[-1])
        self.assertEqual(self.client.get(self.url).json()['turns'], [])
        self.assertEqual(Trace.objects.get(practice_attempt=self.attempt).status, Trace.Status.FAILED)
        self.assertEqual(self.send_turn()[-1], {'content': '完整讲解', 'sources': []})
        self.assertEqual(len(self.client.get(self.url).json()['turns']), 1)

    @patch('web.views.practice.agent.retrieve_via_mcp', side_effect=TimeoutError)
    def test_mcp_timeout_uses_local_retrieval_and_records_the_failure(self, retrieve):
        model = ScriptedReviewModel(replies=[
            AIMessage(content='', tool_calls=[
                {'name': 'search_interview_notes', 'args': {'query': 'RRF 排名融合'}, 'id': 'notes'},
            ]),
            AIMessage(content='查到 RRF 笔记 [RRF-01]。'),
        ])
        with patch('web.views.friend.message.chat.graph.ChatOpenAI', return_value=model):
            result = self.send_turn()[-1]
        retrieve.assert_awaited_once()
        self.assertEqual(result['sources'][0]['transport'], 'local')
        trace = Trace.objects.get(practice_attempt=self.attempt)
        self.assertEqual(trace.status, Trace.Status.SUCCESS)
        self.assertTrue(trace.spans.filter(span_type=Span.SpanType.MCP, status=Span.Status.FAILED).exists())
        self.assertTrue(trace.spans.filter(name='reference_library.local_fallback', status=Span.Status.SUCCESS).exists())
