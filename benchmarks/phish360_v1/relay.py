"""Transparent real-provider response recorder/cache, not a model implementation.

Only qwen-plus chat completions are forwarded to the configured real endpoint.
Cache entries contain exact provider bytes. No fabricated predictions, fallback
model or dataset host requests are implemented here. Keys never enter logs.
"""
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
import requests
from .data import dump


class ProviderRelay:
    def __init__(self,base,root):
        self.base=base.rstrip('/');self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.records=[];self.sample=None;self.lock=threading.Lock();self.calls=0;self.distinct_samples=set()
    def handler(self):
        relay=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                if self.path!='/v1/chat/completions':self.send_error(404);return
                body=self.rfile.read(int(self.headers['Content-Length']))
                value=json.loads(body)
                if value.get('model')!='qwen-plus':self.send_error(403,'Frozen model only');return
                if int(value.get('max_tokens',2000))>2000:self.send_error(403,'Output budget');return
                key=hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
                cache=relay.root/'cache'/key
                cached=cache.with_suffix('.json');datafile=cache.with_suffix('.bin')
                request_id=hashlib.sha256((str(time.time_ns())+key).encode()).hexdigest()[:16]
                started=time.monotonic()
                entry={'id':request_id,'sample_id':relay.sample,'request_hash':key,'model':value['model'],
                       'stream':bool(value.get('stream')),'actual_cost':'NOT_AVAILABLE','provider_usage':None}
                with relay.lock:
                    relay.distinct_samples.add(relay.sample)
                    sample_calls=sum(1 for x in relay.records if x['sample_id']==relay.sample and not x.get('cache_hit'))
                    if not relay.sample or len(relay.distinct_samples)>10 or relay.calls>=50 or sample_calls>=5:
                        self.send_error(429,'Pilot model-call budget reached');return
                try:
                    if cached.exists() and datafile.exists():
                        meta=json.loads(cached.read_text(encoding='utf8'));payload=datafile.read_bytes()
                        self.send_response(meta['status']);self.send_header('Content-Type',meta['content_type']);self.end_headers();self.wfile.write(payload)
                        entry.update(cache_hit=True,http_status=meta['status'],provider_usage=meta.get('usage'),provider_model=meta.get('provider_model'))
                    else:
                        with relay.lock:relay.calls+=1
                        # Keys forwarded in memory only; no redirects or proxy auto retries.
                        response=requests.post(relay.base+'/chat/completions',data=body,
                            headers={'Authorization':self.headers.get('Authorization',''),'Content-Type':'application/json'},
                            stream=True,timeout=(15,60),allow_redirects=False)
                        self.send_response(response.status_code);self.send_header('Content-Type',response.headers.get('Content-Type','application/json'));self.end_headers()
                        chunks=[];usage=None;model=None
                        for chunk in response.iter_content(chunk_size=1024):
                            chunks.append(chunk);self.wfile.write(chunk);self.wfile.flush()
                        payload=b''.join(chunks)
                        decoded=payload.decode('utf8',errors='replace')
                        if value.get('stream'):
                            for line in decoded.splitlines():
                                if not line.startswith('data: ') or line=='data: [DONE]':continue
                                try:
                                    event=json.loads(line[6:]);usage=event.get('usage') or usage;model=event.get('model') or model
                                except ValueError:pass
                        else:
                            try:event=json.loads(decoded);usage=event.get('usage');model=event.get('model')
                            except ValueError:pass
                        entry.update(cache_hit=False,http_status=response.status_code,provider_usage=usage,provider_model=model)
                        if response.status_code==200:
                            cache.parent.mkdir(parents=True,exist_ok=True);datafile.write_bytes(payload)
                            dump(cached,{'status':response.status_code,'content_type':response.headers.get('Content-Type','application/json'),
                                         'usage':usage,'provider_model':model,'sha256':hashlib.sha256(payload).hexdigest()})
                        else:entry['provider_error']=decoded[:600]
                    dump(relay.root/'requests'/(request_id+'.json'),{'sample_id':relay.sample,'request':value})
                except Exception as exc:entry['error_type']=type(exc).__name__
                finally:
                    entry['elapsed_ms']=round((time.monotonic()-started)*1000)
                    with relay.lock:relay.records.append(entry)
                    dump(relay.root/'responses'/(request_id+'.json'),entry)
        return Handler
    @contextmanager
    def serve(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),self.handler())
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield f'http://127.0.0.1:{server.server_port}/v1'
        finally:server.shutdown();thread.join(timeout=5);server.server_close()
