"""Trace labels come from business relations, not absence of an old character."""
import uuid
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from web.models.user import UserProfile
from web.models.observability import Trace
from web.models.scamcheck import InvestigationCase, InvestigationJob
from web.models.practice import PracticeAttempt


class TraceSceneTests(TestCase):
    def setUp(self):
        self.admin=User.objects.create_user('scene-admin',is_staff=True)
        self.owner=User.objects.create_user('scene-owner')
        self.profile=UserProfile.objects.create(user=self.owner)
        self.case=InvestigationCase.objects.create(owner=self.owner)
        self.client=APIClient();self.client.force_authenticate(self.admin)

    def trace(self,text='renamed request',kind=None):
        trace=Trace.objects.create(user=self.profile,input=text)
        if kind:InvestigationJob.objects.create(case=self.case,kind=kind,trace_id=trace.trace_id)
        return trace

    def assert_scene(self,trace,scene,label):
        listed=self.client.get('/api/observability/traces/').data
        detail=self.client.get(f'/api/observability/traces/{trace.trace_id}/').data['trace']
        row=next(t for t in listed['traces'] if t['trace_id']==str(trace.trace_id))
        for value in [row,detail]:
            self.assertEqual((value['scene'],value['scene_label']),(scene,label))
            self.assertEqual(value['character'],label)

    def test_job_relation_classifies_chat_even_if_input_title_changes(self):
        self.assert_scene(self.trace(kind='chat'),'information_check','信息核验')

    def test_parse_and_investigate_job_labels_are_distinct(self):
        self.assert_scene(self.trace(kind='parse'),'material_parsing','材料解析')
        self.assert_scene(self.trace(kind='investigate'),'information_check','信息核验')

    def test_legacy_system_prefixes_work_without_retained_job(self):
        for text,scene,label in [('信息核验 case=old','information_check','信息核验'),
                                 ('ScamCheck case=old','information_check','信息核验'),
                                 ('Parse artifact=old','material_parsing','材料解析')]:
            with self.subTest(text=text):self.assert_scene(self.trace(text),scene,label)

    def test_unknown_task_is_not_mislabelled_as_practice(self):
        self.assert_scene(self.trace('其他系统任务'),'other','其他任务')

    def test_real_practice_relation_preserves_its_label(self):
        attempt=PracticeAttempt.objects.create(user=self.owner,request_id=uuid.uuid4(),question_key='q',question_text='q',answer='a')
        trace=self.trace('信息核验 case=user-provided-text')
        trace.practice_attempt=attempt;trace.save(update_fields=['practice_attempt'])
        self.assert_scene(trace,'practice','错题复盘')

    def test_foreign_owner_job_does_not_reclassify_trace(self):
        foreign=User.objects.create_user('foreign')
        case=InvestigationCase.objects.create(owner=foreign)
        trace=self.trace('unrelated')
        InvestigationJob.objects.create(case=case,kind='chat',trace_id=trace.trace_id)
        self.assert_scene(trace,'other','其他任务')

    def test_scene_serialization_does_not_rewrite_history_or_spans(self):
        trace=self.trace('信息核验 case=historical')
        original=(trace.input,trace.total_tokens,trace.duration_ms,trace.status)
        self.assert_scene(trace,'information_check','信息核验')
        trace.refresh_from_db()
        self.assertEqual((trace.input,trace.total_tokens,trace.duration_ms,trace.status),original)

    def test_ordinary_users_still_cannot_read_trace(self):
        trace=self.trace(kind='chat');self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get('/api/observability/traces/').status_code,403)
        self.assertEqual(self.client.get(f'/api/observability/traces/{trace.trace_id}/').status_code,403)
