import os
from unittest.mock import Mock, patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase

from web.models.scamcheck import Artifact, Evidence, InvestigationCase
from web.scamcheck.attachment_context import select_evidence
from web.scamcheck.attachment_vectors import AttachmentVectorStore, chunks, embedding_question, semantic_hits


class AttachmentRetrievalTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='attachment-owner')
        self.case = InvestigationCase.objects.create(owner=self.owner)
        self.artifact = self.document(self.case)
        for number in range(51):
            self.evidence(self.artifact, f'交付流程说明和维护约定 {number}')

    def document(self, case):
        return Artifact.objects.create(case=case, artifact_type='document', extraction_status='completed',
                                       original_filename='contract.pdf', file_hash=uuid4().hex)

    def evidence(self, artifact, content, page=1, **kwargs):
        return Evidence.objects.create(case=artifact.case, artifact=artifact, content=content,
                                       source_location={'page_number': page, 'segment_id': str(uuid4())}, **kwargs)

    def test_semantic_result_can_restore_a_late_chunk_and_preserves_citation(self):
        source = self.evidence(self.artifact, '履约申请流程和签约主体。' * 45 + '保证金原路返还。', page=12)
        ids = {str(self.artifact.pk)}
        baseline = select_evidence(self.case, '我退出以后还能拿回来吗？', ids, 0, semantic_lookup=lambda: {})
        self.assertNotIn(str(source.pk), {item['evidence_id'] for item in baseline})
        hybrid = select_evidence(self.case, '我退出以后还能拿回来吗？', ids, 0,
                                 semantic_lookup=lambda: {source.pk: 400})
        self.assertEqual(hybrid[0]['evidence_id'], str(source.pk))
        self.assertEqual(hybrid[0]['source_location']['page_number'], 12)
        self.assertIn('保证金原路返还', hybrid[0]['content'])

    def test_recalled_evidence_must_be_active_and_in_the_current_case(self):
        other_owner = User.objects.create_user(username='other-owner')
        other = self.document(InvestigationCase.objects.create(owner=other_owner))
        secret = self.evidence(other, '其他用户条款')
        inactive = self.evidence(self.artifact, '已更正条款', active=False)
        hybrid = select_evidence(self.case, '看看合同', set(), 0,
                                 semantic_lookup=lambda: {secret.pk: 0, inactive.pk: 0})
        self.assertTrue(hybrid)
        self.assertFalse({str(secret.pk), str(inactive.pk)} & {item['evidence_id'] for item in hybrid})

    def test_page_and_current_image_paths_do_not_call_embeddings(self):
        source = self.evidence(self.artifact, '保证金应原路返还', page=12)
        lookup = Mock()
        hits = select_evidence(self.case, '第12页的条款是什么？', {str(self.artifact.pk)}, 0, semantic_lookup=lookup)
        self.assertEqual(hits[0]['evidence_id'], str(source.pk))
        select_evidence(self.case, '靠谱吗？', {str(self.artifact.pk)}, 0,
                        current_only=True, semantic_lookup=lookup)
        lookup.assert_not_called()

    def test_provider_timeout_keeps_lexical_results(self):
        with patch.dict(os.environ, {'SCAMCHECK_ATTACHMENT_VECTORS': '1', 'SCAMCHECK_PGVECTOR_DSN': 'configured'}):
            with patch.object(AttachmentVectorStore, 'retrieve', side_effect=TimeoutError):
                self.assertEqual(semantic_hits(self.case, '退款'), {})
                self.assertTrue(select_evidence(self.case, '退款', set(), 0))

    def test_overlapping_windows_preserve_offsets(self):
        key = uuid4()
        pieces = list(chunks([(key, '文字' * 250)]))
        self.assertEqual([(pk, offset, len(text)) for pk, offset, text in pieces],
                         [(key, 0, 480), (key, 400, 100)])

    def test_embedding_query_drops_response_directives_but_keeps_the_topic(self):
        self.assertEqual(embedding_question(
            '请核验刚刚上传的文件。中途不做了，之前交的钱还能拿回来吗？请用两句话回答，并引用相关原文。'
        ), '中途不做了，之前交的钱还能拿回来吗')
        self.assertEqual(embedding_question('请核验合同中不能退款的条件，引用原文。'), '请核验合同中不能退款的条件')
        self.assertEqual(embedding_question('请核验上传的附件。'), '请核验上传的附件。')
