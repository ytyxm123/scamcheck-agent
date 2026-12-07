"""Deployment-specific regression checks; no real model calls."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch,AsyncMock
from datetime import timedelta
from django.test import TestCase


class CloudDeploymentTests(TestCase):
    def test_ocr_mcp_read_budget_matches_existing_outer_budget(self):
        from web.scamcheck.mcp_bridge import ocr_artifact
        fake={'input_schema':{},'result':{'text_lines':[{'text':'收费3000元','bbox':[0,0,40,15],'confidence':.9}]}}
        artifact=SimpleNamespace(storage_name='case/a.png')
        with patch('web.scamcheck.mcp_bridge.session_call',new=AsyncMock(return_value=fake)) as call,patch('web.scamcheck.files.controlled_path',return_value=Path('/tmp/a.png')):
            result=ocr_artifact(artifact)
        connection=call.call_args.args[0]
        self.assertEqual(connection['session_kwargs']['read_timeout_seconds'],timedelta(seconds=180))
        self.assertEqual(result['segments'][0]['text'],'收费3000元')
        self.assertEqual(result['structured_content']['ocr_transport'],'MCP stdio')

    def test_linux_parser_lock_excludes_windows_and_gpu_variants(self):
        root=Path(__file__).resolve().parents[2]
        text=(root/'deploy/requirements-parsing-linux.txt').read_text(encoding='utf8')
        self.assertNotIn('pywin32==',text)
        self.assertIn('torch==2.15.0+cpu',text)
        self.assertIn('torchvision==0.29.2+cpu',text)

    def test_small_host_ocr_factory_pins_real_mobile_weights(self):
        root=Path(__file__).resolve().parents[2]
        text=(root/'backend/document_processing/ocr_mcp_entry.py').read_text(encoding='utf8')
        self.assertIn("text_detection_model_name='PP-OCRv5_mobile_det'",text)
        self.assertIn("text_recognition_model_name='PP-OCRv5_mobile_rec'",text)
