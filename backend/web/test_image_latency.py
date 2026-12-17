from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from langchain_core.messages import AIMessageChunk
from rest_framework.test import APIClient

from web.management.commands.scamcheck_worker import run_one
from web.models.scamcheck import Artifact, Evidence, InvestigationCase, InvestigationJob
from web.scamcheck.chat import ChatInvestigation
from web.scamcheck.mcp_bridge import OCRSession


class ImageLatencyTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        settings = override_settings(SCAMCHECK_PRIVATE_ROOT=temp.name)
        settings.enable()
        self.addCleanup(settings.disable)
        owner = User.objects.create_user(username='screenshot-latency')
        self.case = InvestigationCase.objects.create(owner=owner)
        self.client = APIClient()
        self.client.force_authenticate(owner)
        self.image = Artifact.objects.create(case=self.case, original_filename='screenshot.png',
                                             file_hash='current', artifact_type='image', extraction_status='completed')
        self.ocr = Evidence.objects.create(case=self.case, artifact=self.image, content='申请状态：待面试', evidence_type='ocr')
        old = Artifact.objects.create(case=self.case, original_filename='old.png',
                                      file_hash='old', artifact_type='image')
        self.old_evidence = Evidence.objects.create(case=self.case, artifact=old, content='旧截图：培训费 999 元')

    def job(self, text):
        response = self.client.post(f'/api/scamcheck/cases/{self.case.id}/turns/', {
            'message': text, 'request_id': str(uuid4()), 'artifact_ids': [str(self.image.id)],
        }, format='json')
        self.assertEqual(response.status_code, 202)
        return InvestigationJob.objects.get(pk=response.data['job']['job_id'])

    def test_single_screenshot_risk_question_uses_current_evidence_without_planning(self):
        job = self.job('靠谱吗？')
        text = f'这张截图显示待面试 [证据:{self.ocr.id}]。'
        with patch('web.scamcheck.agent.MemoryGraph.create_app') as planner, \
                patch('web.scamcheck.chat.answer_model') as model:
            model.return_value.stream.return_value = [AIMessageChunk(content=text)]
            run_one()
        job.refresh_from_db()
        self.assertEqual(job.result['stop_reason'], 'image_review')
        planner.assert_not_called()
        self.assertEqual(job.response_message.metadata['evidence_ids'], [str(self.ocr.id)])
        self.assertNotIn('999', model.return_value.stream.call_args.args[0][1].content)
        self.assertFalse(job.tool_invocations.exists())

    def test_comparison_keeps_previous_evidence_and_planning(self):
        agent = ChatInvestigation(self.job('比较两张截图，之前的收费是否一致'))
        self.assertFalse(agent.image_review_only)
        self.assertIn(str(self.old_evidence.id), [e['evidence_id'] for e in agent.attachment_evidence()])

    def test_warmed_ocr_keeps_default_ttl_and_releases_on_memory_pressure(self):
        ocr = OCRSession()
        ocr.last_use = 20
        with patch('web.scamcheck.mcp_bridge.time.monotonic', return_value=250), \
                patch('web.scamcheck.mcp_bridge.ocr_memory_pressure', return_value=False):
            ocr.expire()
        self.assertEqual(ocr.last_use, 20)
        with patch('web.scamcheck.mcp_bridge.time.monotonic', return_value=261), \
                patch('web.scamcheck.mcp_bridge.ocr_memory_pressure', return_value=True):
            ocr.expire()
        self.assertIsNone(ocr.last_use)

    def test_warmed_ocr_releases_when_idle_limit_expires(self):
        ocr = OCRSession()
        ocr.last_use = 10
        with patch('web.scamcheck.mcp_bridge.time.monotonic', return_value=1210):
            ocr.expire()
        self.assertIsNone(ocr.last_use)
