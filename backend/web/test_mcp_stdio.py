"""Actual subprocess fd tests; no fake MCP or OCR results."""
import json
import subprocess
import sys
from django.conf import settings
from django.test import SimpleTestCase


class MCPStdoutIsolationTests(SimpleTestCase):
    def test_python_native_and_shutdown_diagnostics_never_reach_protocol(self):
        code="""import atexit,json,os
from document_processing.stdio_channel import reserve_protocol_stdout
wire=reserve_protocol_stdout()
print('python diagnostic')
os.write(1,b'native diagnostic\\n')
atexit.register(lambda: os.write(1,b'shutdown diagnostic\\n'))
wire.write(json.dumps({'jsonrpc':'2.0','id':1,'result':'ok'})+'\\n')
wire.flush()
"""
        r=subprocess.run([sys.executable,'-c',code],cwd=settings.BASE_DIR,
                         capture_output=True,text=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout),{'jsonrpc':'2.0','id':1,'result':'ok'})
        self.assertEqual(len(r.stdout.splitlines()),1)
        for text in ['python diagnostic','native diagnostic','shutdown diagnostic']:
            self.assertIn(text,r.stderr)
