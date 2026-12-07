"""Unlabelled live retrieval inspection; deliberately produces no accuracy metrics."""
import argparse,os,sys,json,hashlib
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--runtime',required=True);args=parser.parse_args()
os.environ['DJANGO_SETTINGS_MODULE']='backend.phase7_settings';os.environ['SCAMCHECK_PHASE7_ROOT']=str(ROOT/'.run/phase7'/args.runtime)
sys.path.insert(0,str(ROOT/'backend'))
import django
django.setup()
from web.scamcheck import rag
OUT=ROOT/'benchmarks/phase7_v1/raw_runs'/('rag-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));OUT.mkdir(parents=True,exist_ok=False)
docs=rag.documents();record={'human_reviewed_queries':0,'queries':[],'corpus_documents':len(docs),'chunks':len(docs),
    'chunking':'one short authored summary per document; no recursive chunker used',
    'corpus_sha256':hashlib.sha256((ROOT/'backend/web/scamcheck/knowledge.json').read_bytes()).hexdigest(),
    'metadata':[{k:d.get(k) for k in ['document_id','title','published_at','updated_at','source_url','license']} for d in docs],
    'metrics':{'recall_at_5':None,'recall_at_10':None,'mrr_at_10':None,'ndcg_at_10':None,'reranker_before_after':None}}
for query in ['招聘入职前收培训费该核对什么？','公司和培训机构不一致，收费如何核对？','郑州明天天气怎么样']:
    result=rag.search(query,5);record['queries'].append({'query':query,'human_gold':None,'result':result})
    (OUT/'retrieval.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
print('Unlabelled retrieval recorded',OUT,flush=True)
