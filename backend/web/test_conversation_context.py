from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from web.models.scamcheck import Artifact, Evidence, InvestigationCase, InvestigationJob
from web.scamcheck.attachment_context import select_evidence
from web.scamcheck.chat import ChatInvestigation, fit_answer_context
from web.scamcheck.conversation_memory import prepare_history, user_preferences
from web.views.friend.message.memory.retrieval import token_count


@contextmanager
def span(*args):
    yield SimpleNamespace(input_tokens=0, output_tokens=0)


class ContextMemoryTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='context-owner')
        self.case = InvestigationCase.objects.create(owner=self.owner)

    def job(self, text):
        message = self.case.messages.create(role='user', content=text)
        response = self.case.messages.create(role='assistant', content='', status='pending')
        return InvestigationJob.objects.create(case=self.case, kind='chat', message=message, response_message=response)

    def test_short_history_uses_all_unsummarized_text_and_only_the_current_case(self):
        self.case.state = {'summary': '旧核验结果'}
        self.case.save(update_fields=['state'])
        for i in range(12):
            self.case.messages.create(role='user', content=f'旧约束{i}')
        other = InvestigationCase.objects.create(owner=self.owner)
        other.messages.create(role='user', content='其他会话')
        model = Mock()
        summary, messages = prepare_history(self.job('继续'), model, span)
        self.assertEqual(summary, '')
        self.assertEqual(len(messages), 12)
        self.assertEqual(messages[0]['content'], '旧约束0')
        model.assert_not_called()
        self.assertNotIn('其他会话', str(messages))

    @override_settings(SCAMCHECK_CONTEXT_BUDGETS={'history': 440, 'recent': 210})
    def test_compaction_commits_cursor_and_does_not_resummarize_covered_messages(self):
        self.case.messages.create(role='user', content='最初要求是只查退款。')
        for i in range(12):
            self.case.messages.create(role='assistant' if i % 2 else 'user', content=f'探讨合同条款{i}。' * 16)
        job = self.job('继续查')
        model = Mock()
        model.return_value.invoke.return_value = SimpleNamespace(
            content='用户只想核验退款。', usage_metadata={}, response_metadata={},
        )
        summary, messages = prepare_history(job, model, span)
        self.assertEqual(summary, '用户只想核验退款。')
        self.assertIn('最初要求', model.return_value.invoke.call_args.args[0][1].content)
        self.case.refresh_from_db()
        cursor = self.case.state['conversation_summary']['through_message_id']
        self.assertLess(cursor, job.message_id)
        self.assertTrue(self.case.messages.filter(pk=cursor).exists())
        model.reset_mock()
        prepare_history(job, model, span)
        if model.called:
            self.assertNotIn('最初要求', model.return_value.invoke.call_args.args[0][1].content)

    @override_settings(SCAMCHECK_CONTEXT_BUDGETS={'history': 300, 'recent': 130})
    def test_failed_summary_preserves_cursor_and_input_history(self):
        first = self.case.messages.create(role='user', content='已经整理的消息')
        saved = {'text': '旧摘要', 'through_message_id': first.id}
        self.case.state = {'conversation_summary': saved}
        self.case.save(update_fields=['state'])
        self.case.messages.create(role='assistant', content='很长的历史' * 500)
        self.case.messages.create(role='user', content='最近一条')
        model = Mock()
        model.return_value.invoke.side_effect = TimeoutError()
        summary, messages = prepare_history(self.job('下一步'), model, span)
        self.case.refresh_from_db()
        self.assertEqual(self.case.state['conversation_summary'], saved)
        self.assertEqual(summary, '旧摘要')
        self.assertEqual(messages[-1]['content'], '最近一条')
        self.assertEqual(self.case.messages.count(), 5)
        model.return_value.invoke.assert_called_once()

    def test_explicit_preference_update_is_source_linked_and_ignores_quotes(self):
        first = self.case.messages.create(role='user', content='以后先给结论。')
        quoted = self.case.messages.create(role='user', content='附件中写着“以后详细解释”。')
        latest = self.case.messages.create(role='user', content='以后详细解释。')
        preferences = user_preferences({}, first)
        self.assertEqual(user_preferences(preferences, quoted), preferences)
        updated = user_preferences(preferences, latest)
        self.assertEqual(updated['answer_style']['message_id'], latest.pk)
        self.assertEqual(user_preferences(updated, first), updated)

    def test_search_finds_late_page_and_preserves_source_and_case_scope(self):
        document = Artifact.objects.create(case=self.case, original_filename='合同.pdf', file_hash='abc')
        Evidence.objects.bulk_create([
            Evidence(case=self.case, artifact=document, content=f'无关内容{i}。', source_location={'page_number': 1})
            for i in range(210)
        ])
        expected = Evidence.objects.create(
            case=self.case, artifact=document, content='押金在合同结束后十个工作日内退还。',
            source_location={'page_number': 20},
        )
        other = InvestigationCase.objects.create(owner=self.owner)
        Evidence.objects.create(case=other, artifact=document, content='押金诈骗退款', source_location={'page_number': 20})
        hits = select_evidence(self.case, '第20页押金多久退还？', {str(document.pk)}, 0)
        self.assertEqual(hits[0]['evidence_id'], str(expected.pk))
        self.assertEqual(hits[0]['source_location']['page_number'], 20)
        self.assertNotIn('押金诈骗退款', [hit['content'] for hit in hits])

    def test_fitting_prioritizes_current_question_evidence_and_recent_messages(self):
        context = {
            'latest_instruction': '押金几天退？',
            'evidence': [{'content': '押金十天退回', 'evidence_id': 'source'}] * 80,
            'messages': [{'role': 'user', 'content': '只读合同'},
                         {'role': 'assistant', 'content': '已收到合同'}],
            'memory_summary': '用户核验押金。',
            'observations': [{'result': '长工具结果' * 1000}],
        }
        selected, payload = fit_answer_context(context, budget=350)
        self.assertLessEqual(token_count(payload), 350)
        self.assertEqual(selected['latest_instruction'], context['latest_instruction'])
        self.assertTrue(selected['evidence'])
        self.assertEqual(selected['messages'], context['messages'])

    def test_recalling_users_previous_instructions_does_not_require_file_evidence(self):
        question = '我最初定下的核验范围和答复格式是什么？'
        self.assertEqual(ChatInvestigation(self.job(question)).explicit_scope(), 'conversation')
        question = '看一下我最初给你说过的那张截图。'
        self.assertEqual(ChatInvestigation(self.job(question)).explicit_scope(), 'material')
