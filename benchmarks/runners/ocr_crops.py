"""Aligned transcription diagnostics on publicly annotated OmniDocBench crops.
This is not OCRBench, and crops at two resolutions are paired observations.
"""
import json,subprocess,time,math
from PIL import Image
from .common import ROOT,Experiment,sha
from benchmarks.adapters.omnidocbench_adapter import adapt
from benchmarks.metrics import transcription
def main():
    raw=ROOT/'datasets/omnidocbench/raw';manifest=json.loads((ROOT/'manifests/phase8_omni_subset.json').read_text(encoding='utf8'))
    for name,h in manifest['files'].items():
        if sha(raw/name)!=h:raise ValueError('Frozen input changed')
    exp=Experiment('ocr-crops',{'dataset':manifest,'selection':'first ordered nonignored text block >=20 characters per selected page, before predictions',
        'scales':[1,.5],'parser':'existing PP-OCRv5 mobile CPU threads2 MKLDNN off','ground_truth':'official block transcription; annotated crop, not entire QA answer',
        'word_tokenization':'whitespace diagnostic, Chinese WER is not linguistic WER'})
    records=[]
    for page in json.loads((raw/'selected.json').read_text(encoding='utf8')):
        sample=adapt(page);block=next(b for b in sample['text_blocks'] if len(b['text'])>=20)
        xs=block['poly'][::2];ys=block['poly'][1::2]
        for scale in [1,.5]:
            sid=sample['sample_id']+'-'+str(block['anno_id'])+'-'+str(scale)
            with Image.open(raw/sample['sample_id']) as im:
                crop=im.crop((max(0,math.floor(min(xs))),max(0,math.floor(min(ys))),min(im.width,math.ceil(max(xs))),min(im.height,math.ceil(max(ys)))))
                crop=crop.resize((max(1,round(crop.width*scale)),max(1,round(crop.height*scale))))
                image=exp.path/(sid+'.png');image.parent.mkdir(parents=True,exist_ok=True);crop.save(image)
            output=exp.path/(sid+'.json');started=time.perf_counter()
            try:
                with (exp.path/(sid+'.log')).open('w',encoding='utf8') as f:
                    subprocess.run([str(ROOT.parent/'.venv-parsing/Scripts/python.exe'),str(ROOT.parent/'backend/document_processing/parse_local.py'),str(image),str(output)],stdout=f,stderr=f,timeout=180,check=True)
                parsed=json.loads(output.read_text(encoding='utf8'));prediction='\n'.join(s['text'] for s in parsed['segments'])
                r={'status':parsed['status'],'language':sample['page']['page_attribute']['language'],'scale':scale,'reference':block['text'],'prediction':prediction,
                    'metrics':transcription(block['text'],prediction),'elapsed_ms':(time.perf_counter()-started)*1000,'annotation_id':block['anno_id'],'polygon':block['poly']}
            except Exception as exc:r={'status':'failed','error_type':type(exc).__name__}
            records.append(exp.output(sid,r));print(sid,r['status'],flush=True)
    exp.finish({'paired_outputs':len(records),'independent_source_pages':2,'completed':sum(r['status']=='completed' for r in records),'official_benchmark_score':False})
    print(exp.path)
if __name__=='__main__':main()
