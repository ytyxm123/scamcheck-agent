"""Official PaddleOCR MCP server with a CPU compatibility factory override.

Windows Paddle 3.x oneDNN PIR can raise NotImplementedError. The official CLI
does not expose enable_mkldnn; leave its protocol, schemas and tools intact and
inject the same tested CPU parameters used by the local-library fallback.
"""
import os
os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK','True')
from functools import partial
from stdio_channel import reserve_protocol_stdout
_protocol_stdout=reserve_protocol_stdout()
# Use the official transport's explicit output stream. Its default fd restore
# can expose native shutdown output to older clients after a successful call.
import anyio
from mcp.server.stdio import stdio_server
import fastmcp.server.mixins.transport as transport
transport.stdio_server=partial(stdio_server,stdout=anyio.wrap_file(_protocol_stdout))
import paddleocr_mcp.inference.ocr.local as provider
_PaddleOCR=provider.PaddleOCR


class LazyPaddleOCR:
    """Discovery needs schemas, not loaded model weights. Predict stays real."""
    def __init__(self,**kwargs):
        self.options=kwargs
        self.engine=None

    def predict(self,*args,**kwargs):
        if self.engine is None:
            self.engine=_PaddleOCR(**self.options)
        return self.engine.predict(*args,**kwargs)

# Current PaddleOCR releases otherwise select v6 defaults even when the MCP
# server is named PP-OCRv5 and a v5 pipeline YAML was supplied. Pin the actual
# lightweight weights used by this project's image parser on the small host.
provider.PaddleOCR=partial(LazyPaddleOCR,enable_mkldnn=False,cpu_threads=2,
    ocr_version='PP-OCRv5',text_detection_model_name='PP-OCRv5_mobile_det',
    text_recognition_model_name='PP-OCRv5_mobile_rec',
    use_doc_orientation_classify=False,use_doc_unwarping=False,use_textline_orientation=False)
from paddleocr_mcp.__main__ import main

if __name__=='__main__':main()
