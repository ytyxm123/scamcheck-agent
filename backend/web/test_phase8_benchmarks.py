"""Metric contracts, annotation gates, frozen-manifest and adapter boundaries."""
import sys,tempfile
from pathlib import Path
from django.test import SimpleTestCase
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from benchmarks.metrics import transcription,ranking,reviewed_qrels,fraction
from benchmarks.adapters.fraud_r1_adapter import require_permission,adapt
from benchmarks.adapters.ocrbench_adapter import adapt as ocr_adapt
from benchmarks.adapters.omnidocbench_adapter import adapt as doc_adapt

class Phase8MetricTests(SimpleTestCase):
    def test_cer_preserves_errors_and_can_exceed_one(self):
        self.assertEqual(transcription('ab','ac')['cer'],.5);self.assertGreater(transcription('a','abcd')['cer'],1)
    def test_whitespace_normalization_and_chinese_wer_name(self):
        r=transcription('你好 世界','你好\n世界');self.assertEqual(r['cer'],0);self.assertEqual(r['wer_whitespace'],0)
    def test_empty_reference_not_perfect_score(self):self.assertIsNone(transcription('','abc')['cer'])
    def test_ranking_known_answer(self):
        r=ranking(['x','a','b'],{'a':2,'b':1});self.assertEqual(r['recall_at_5'],1);self.assertEqual(r['mrr_at_10'],.5);self.assertLess(r['ndcg_at_10'],1)
    def test_missing_relevant_doc_stays_in_recall_denominator(self):self.assertEqual(ranking(['a'],{'a':2,'b':2})['recall_at_5'],.5)
    def test_duplicate_rank_rejected(self):
        with self.assertRaises(ValueError):ranking(['a','a'],{'a':2})
    def test_empty_gold_not_recall_one(self):self.assertIsNone(ranking(['a'],{})['recall_at_5'])
    def test_llm_or_pending_not_human_gold(self):
        row={'query_id':'q','document_id':'d','relevance_grade':2,'annotator':'AI','annotation_reason':'test','review_status':'pending','annotator_type':'model'}
        with self.assertRaises(ValueError):reviewed_qrels([row],'q',['d'])
    def test_missing_negative_judgments_rejected(self):
        with self.assertRaises(ValueError):reviewed_qrels([],'q',['d'])
    def test_confirmed_human_labels_accepted(self):
        r={'query_id':'q','document_id':'d','relevance_grade':2,'annotator':'reviewer','annotator_type':'human','review_status':'confirmed','annotation_reason':'direct'}
        self.assertEqual(reviewed_qrels([r],'q',['d']),{'d':2})
    def test_restricted_fraud_not_sent_without_transfer_right(self):
        with self.assertRaises(PermissionError):require_permission({'research_use_confirmed':True})
    def test_augmented_fraud_not_claimed_real(self):self.assertIn('not_all_real',adapt({})['source_nature'])
    def test_ocr_qa_not_full_transcript(self):self.assertFalse(ocr_adapt({'question_type':'Document-Oriented VQA'})['cer_eligible'])
    def test_ignored_document_text_excluded(self):
        d=doc_adapt({'page_info':{'image_path':'x'},'layout_dets':[{'category_type':'text_block','text':'secret','ignore':True}]});self.assertEqual(d['reference_text'],'')
    def test_zero_denominator_not_zero_failure(self):self.assertIsNone(fraction(0,0)['value'])
    def test_none_reading_order_retained_without_sort_failure(self):
        d=doc_adapt({'page_info':{'image_path':'x'},'layout_dets':[{'category_type':'text_block','text':'x','order':None}]});self.assertEqual(d['reference_text'],'x')
    def test_append_only_output_refuses_overwrite(self):
        from benchmarks.runners.common import dump
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'record.json';dump(path,{'value':1})
            with self.assertRaises(FileExistsError):dump(path,{'value':2})
    def test_known_graded_ndcg_ideal_one(self):self.assertAlmostEqual(ranking(['a','b'],{'a':2,'b':1})['ndcg_at_10'],1)
