import os,sys,json,argparse
from pathlib import Path
from .common import Experiment,ROOT,sha
from benchmarks.metrics import reviewed_qrels,ranking
def main():
    p=argparse.ArgumentParser();p.add_argument('--annotations');args=p.parse_args();sys.path.insert(0,str(ROOT.parent/'backend'))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','backend.settings')
    import django
    django.setup()
    from web.views.friend.message.memory.config import setting
    folder=ROOT/'datasets/rag/v1';manifest=json.loads((folder/'manifest.json').read_text(encoding='utf8'))
    for name,expected in manifest['files'].items():
        if sha(folder/name)!=expected:raise ValueError('Frozen dataset changed')
    docs=json.loads((folder/'corpus.json').read_text(encoding='utf8'));queries=json.loads((folder/'queries.json').read_text(encoding='utf8'))
    annotations=json.loads(Path(args.annotations).read_text(encoding='utf8')) if args.annotations else []
    exp=Experiment('rag-pilot',{'dataset':manifest,'embedding_model':setting('EMBEDDING_MODEL'),'dimensions':setting('EMBEDDING_DIMENSIONS'),'rrf_k':60,'top_k':10,'model_alias_not_revision':True,'D':'unavailable'})
    from benchmarks.adapters.rag_adapter import retrieve_all
    outputs,dimensions=retrieve_all(docs,queries,exp.path/'index.lance')
    for result in outputs:
        try:gold=reviewed_qrels(annotations,result['query']['query_id'],[d['document_id'] for d in docs])
        except ValueError:gold=None
        result['human_gold_status']='confirmed' if gold is not None else 'pending'
        result['metrics']={name:ranking([r['document_id'] for r in result[name]['rows']],gold) if gold is not None else None for name in ['A','B','C']}
        exp.output(result['query']['query_id'],result)
    exp.finish({'queries':len(outputs),'human_confirmed_queries':sum(r['human_gold_status']=='confirmed' for r in outputs),'dimensions':dimensions,'formal_metrics':None if not annotations else 'see per-query records','D_status':'not_run'})
    print(exp.path)
if __name__=='__main__':main()
