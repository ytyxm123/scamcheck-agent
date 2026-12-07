"""Conversation boundaries at the job, checkpoint, LLM and SSE layers."""
import json
import tempfile
import uuid
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from langchain_core.messages import AIMessage, AIMessageChunk
from rest_framework.test import APIClient

from web.models.scamcheck import InvestigationCase, CaseMessage, InvestigationJob, Artifact, Evidence
from web.scamcheck.chat import ChatInvestigation
from web.management.commands.scamcheck_worker import run_one


class ChatIsolationTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = override_settings(SCAMCHECK_PRIVATE_ROOT=temp.name)
        config.enable()
        self.addCleanup(config.disable)
        self.user = User.objects.create_user('isolated-chats')
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.a = InvestigationCase.objects.create(owner=self.user, title='A')
        self.b = InvestigationCase.objects.create(owner=self.user, title='B')

    def turn(self, case, content='我是谁？'):
        r = self.client.post(f'/api/scamcheck/cases/{case.id}/turns/',
                             {'request_id': str(uuid.uuid4()), 'message': content})
        self.assertEqual(r.status_code, 202, r.data)
        return InvestigationJob.objects.get(pk=r.data['job']['job_id'])

    def capture_models(self, planner=None):
        self.plans, self.answers = [], []

        def plan(value):
            self.plans.append(json.loads(value['messages'][1].content))
            decision = planner(len(self.plans)) if planner else {'finish': True}
            return {'messages': [AIMessage(content=json.dumps(decision))]}

        def answer(messages):
            context = json.loads(messages[1].content)
            self.answers.append(context)
            return [AIMessageChunk(content='本聊天回复：' + context['latest_instruction'])]

        p = patch('web.scamcheck.agent.MemoryGraph.create_app')
        a = patch('web.scamcheck.chat.answer_model')
        self.addCleanup(p.stop)
        self.addCleanup(a.stop)
        p.start().return_value.invoke.side_effect = plan
        a.start().return_value.stream.side_effect = answer

    def test_interleaved_same_owner_chats_never_share_model_context(self):
        self.capture_models()
        for case, text in [(self.a, '我叫甲_MARKER_A，喜欢排球'),
                           (self.b, '我叫乙_MARKER_B，喜欢游泳'),
                           (self.a, '我是谁？'), (self.b, '我是谁？')]:
            self.turn(case, text)
            run_one()
        for i in range(4):
            forbidden = 'MARKER_B' if i % 2 == 0 else 'MARKER_A'
            self.assertNotIn(forbidden, json.dumps(self.plans[i], ensure_ascii=False))
            self.assertNotIn(forbidden, json.dumps(self.answers[i], ensure_ascii=False))
        self.assertIn('MARKER_A', json.dumps(self.answers[2], ensure_ascii=False))
        self.assertIn('MARKER_B', json.dumps(self.answers[3], ensure_ascii=False))

    def test_interrupted_chat_resumes_without_other_chat_checkpoint(self):
        self.capture_models(lambda n: {'needs_input': True, 'questions': ['补充一下？']}
                            if n == 1 else {'finish': True})
        a = self.turn(self.a, '我是甲_MARKER_A')
        run_one()
        a.refresh_from_db()
        self.assertTrue(a.result['needs_input'])
        self.turn(self.b, '我是乙_MARKER_B')
        run_one()
        self.turn(self.a, '继续本聊天')
        run_one()
        self.assertNotIn('MARKER_B', json.dumps(self.answers[-1], ensure_ascii=False))
        self.assertNotIn('MARKER_B', json.dumps(self.plans[-1], ensure_ascii=False))

    def test_new_chat_has_no_previous_summary_evidence_or_messages(self):
        self.a.state = {'summary': 'PRIVATE_A', 'last_observations': [{'tool': 'a', 'result': 'PRIVATE_A'}]}
        self.a.save()
        Evidence.objects.create(case=self.a, content='PRIVATE_A', evidence_type='text')
        CaseMessage.objects.create(case=self.a, role='assistant', content='PRIVATE_A')
        agent = ChatInvestigation(self.turn(self.b))
        context = agent.context({})
        self.assertNotIn('PRIVATE_A', json.dumps(context))
        self.assertEqual(context['memory_summary'], '')
        self.assertEqual(context['evidence'][0]['content'], '我是谁？')

    def test_foreign_checkpoint_rejected_before_load(self):
        agent = ChatInvestigation(self.turn(self.a))
        with self.assertRaisesRegex(ValueError, 'conversation_scope_mismatch'):
            agent.load({'case_id': str(self.b.id), 'observations': [{'tool': 'foreign'}]})

    def test_foreign_state_rejected_before_answer_model(self):
        agent = ChatInvestigation(self.turn(self.a))
        with patch('web.scamcheck.chat.answer_model') as model:
            with self.assertRaisesRegex(ValueError, 'conversation_scope_mismatch'):
                agent.stream_answer({'case_id': str(self.b.id)})
            model.assert_not_called()

    def test_foreign_job_state_rejected_before_context(self):
        agent = ChatInvestigation(self.turn(self.a))
        with self.assertRaisesRegex(ValueError, 'conversation_job_mismatch'):
            agent.context({'case_id': str(self.a.id), 'job_id': str(uuid.uuid4())})

    def test_job_cannot_use_another_chat_user_message(self):
        job = self.turn(self.a)
        job.message = CaseMessage.objects.create(case=self.b, role='user', content='PRIVATE_B')
        job.save()
        with self.assertRaisesRegex(ValueError, 'conversation_scope_mismatch'):
            ChatInvestigation(job)

    def test_job_cannot_write_another_chat_response(self):
        job = self.turn(self.a)
        job.response_message = CaseMessage.objects.create(case=self.b, role='assistant')
        job.save()
        with self.assertRaisesRegex(ValueError, 'conversation_scope_mismatch'):
            ChatInvestigation(job)

    def test_foreign_message_attachment_relation_rejected(self):
        job = self.turn(self.a)
        artifact = Artifact.objects.create(case=self.b, file_hash='foreign', original_filename='b.txt')
        job.message.artifacts.add(artifact)
        with self.assertRaisesRegex(ValueError, 'conversation_scope_mismatch'):
            ChatInvestigation(job)

    def test_sse_events_identify_conversation_job_and_message(self):
        self.capture_models()
        job = self.turn(self.a)
        run_one()
        r = self.client.post(f'/api/scamcheck/jobs/{job.id}/chat-events/')
        payload = b''.join(r.streaming_content).decode()
        events = [json.loads(line[6:]) for line in payload.splitlines()
                  if line.startswith('data: ') and line != 'data: [DONE]']
        self.assertGreaterEqual(len(events), 3)
        for event in events:
            self.assertEqual(event['conversation_id'], str(self.a.id))
            self.assertEqual(event['job_id'], str(job.id))
            self.assertEqual(event['message_id'], job.response_message_id)

    def test_corrupt_job_stream_fails_without_foreign_content(self):
        job = self.turn(self.a)
        job.response_message = CaseMessage.objects.create(case=self.b, role='assistant', content='PRIVATE_B')
        job.save()
        r = self.client.post(f'/api/scamcheck/jobs/{job.id}/chat-events/')
        self.assertEqual(r.status_code, 409)
        self.assertNotIn('PRIVATE_B', str(r.data))

    def test_corrupt_job_cannot_cancel_foreign_response(self):
        job = self.turn(self.a)
        foreign = CaseMessage.objects.create(case=self.b, role='assistant', status='pending')
        job.response_message = foreign
        job.save()
        r = self.client.post(f'/api/scamcheck/jobs/{job.id}/cancel/')
        self.assertEqual(r.status_code, 409)
        foreign.refresh_from_db()
        self.assertEqual(foreign.status, 'pending')

    def test_failed_scope_check_does_not_mark_foreign_response_failed(self):
        job = self.turn(self.a)
        foreign = CaseMessage.objects.create(case=self.b, role='assistant', status='completed', content='PRIVATE_B')
        job.response_message = foreign
        job.save()
        run_one()
        job.refresh_from_db()
        foreign.refresh_from_db()
        self.assertEqual(job.status, 'failed')
        self.assertEqual(job.error, 'ValueError')
        self.assertEqual(foreign.status, 'completed')
        self.assertEqual(foreign.content, 'PRIVATE_B')
