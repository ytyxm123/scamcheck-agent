"""Measure child RSS on controlled fixtures, not server capacity predictions."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil

ROOT=Path(__file__).resolve().parents[1]


def profile(name):
    target=ROOT/'.run/profiles';target.mkdir(parents=True,exist_ok=True)
    python=ROOT/('.venv-parsing/Scripts/python.exe' if os.name=='nt' else '.venv-parsing/bin/python')
    start=time.monotonic();peak=0
    p=subprocess.Popen([str(python),str(ROOT/'backend/document_processing/parse_local.py'),str(ROOT/'.run/fixtures'/name),str(target/(name+'.result.json'))],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    while p.poll() is None:
        try:
            proc=psutil.Process(p.pid)
            rss=sum(x.memory_info().rss for x in [proc]+proc.children(recursive=True) if x.is_running())
            peak=max(peak,rss)
        except psutil.Error:pass
        time.sleep(.2)
    return {'fixture':name,'exit_code':p.returncode,'elapsed_seconds':round(time.monotonic()-start,3),
            'peak_process_tree_rss_mb':round(peak/1024**2,1)}


if __name__=='__main__':
    result={'platform':sys.platform,'physical_cpus':psutil.cpu_count(logical=False),'machine_ram_gb':round(psutil.virtual_memory().total/1024**3,1),
            'runs':[profile('recruitment.png'),profile('recruitment.pdf')],
            'note':'Single author-generated fixture, CPU, cached model files; no concurrency benchmark.'}
    (ROOT/'.run/profiles/hardware.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(result)
