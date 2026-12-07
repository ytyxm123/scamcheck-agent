"""Local-only research subset. No downloaded page is uploaded to model APIs."""
import argparse,json,sys,time,subprocess,os
from pathlib import Path
from .common import Experiment,ROOT,sha
from benchmarks.adapters.omnidocbench_adapter import adapt
from benchmarks.metrics import transcription

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--sample-id');parser.add_argument('--parent-experiment');args=parser.parse_args()
    project=ROOT.parent;raw=ROOT/'datasets/omnidocbench/raw';manifest=json.loads((ROOT/'manifests/phase8_omni_subset.json').read_text(encoding='utf8'))
    for name,expected in manifest['files'].items():
        if sha(raw/name)!=expected:raise ValueError('frozen input changed')
    exp=Experiment('omnidoc-pilot',{'dataset':manifest,'selection':args.sample_id,'parent_experiment':args.parent_experiment,
        'parser':'Docling local CPU existing parse_local.py','ocr':'PP-OCRv5 mobile CPU, mkldnn=False threads=2','official_score':False,
        'scoring':'whole predicted page vs annotated non-table/non-formula text; scope mismatch disclosed, diagnostic only'})
    results=[]
    for page in json.loads((raw/'selected.json').read_text(encoding='utf8')):
        sample=adapt(page)
        if args.sample_id and sample['sample_id']!=args.sample_id:continue
        from PIL import Image
        image=raw/sample['sample_id'];pdf=exp.path/(image.stem+'.pdf');pdf.parent.mkdir(parents=True,exist_ok=True)
        with Image.open(image) as im:im.convert('RGB').save(pdf,'PDF',resolution=150)
        for engine,path in [('paddle',image),('docling',pdf)]:
            output=exp.path/(engine+'-'+image.stem+'.parsed.json');started=time.monotonic()
            try:
                with (exp.path/(engine+'-'+image.stem+'.log')).open('w',encoding='utf8') as log:
                    p=subprocess.run([str(project/'.venv-parsing/Scripts/python.exe'),str(project/'backend/document_processing/parse_local.py'),str(path),str(output)],stdout=log,stderr=log,timeout=300)
                parsed=json.loads(output.read_text(encoding='utf8'));text='\n'.join(s['text'] for s in parsed['segments'])
                result={'engine':engine,'language':sample['page']['page_attribute']['language'],'status':parsed['status'],'exit_code':p.returncode,
                    'reference_text':sample['reference_text'],'predicted_text':text,'metrics':transcription(sample['reference_text'],text),
                    'gold_text_blocks':len(sample['text_blocks']),'gold_tables':len(sample['tables']),'gold_titles':len(sample['titles']),
                    'predicted_table_blocks':sum('table' in str(s['location']) for s in parsed['segments']),
                    'segments':parsed['segments'],'gold_blocks':page['layout_dets'],
                    'elapsed_ms':round((time.monotonic()-started)*1000),'structure_scores':{'TEDS':None,'reading_order_accuracy':None,'bbox_accuracy':None},
                    'structure_reason':'No validated block matching/coordinate alignment; counts not accuracy'}
            except Exception as exc:result={'engine':engine,'status':'failed','error_type':type(exc).__name__,'elapsed_ms':round((time.monotonic()-started)*1000)}
            results.append(exp.output(sample['sample_id'],result));print(engine,sample['sample_id'],result['status'],flush=True)
    exp.finish({'outputs':len(results),'completed':sum(r['status']=='completed' for r in results),'results_scope':'two public research pages; not official OmniDocBench or OCRBench score'})
    print(exp.path,flush=True)
if __name__=='__main__':main()
