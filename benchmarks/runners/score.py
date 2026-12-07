"""Recompute per-query retrieval/transcription metrics without new API calls."""
import argparse,json
from pathlib import Path
from .common import Experiment,sha
from benchmarks.metrics import transcription,ranking,reviewed_qrels
def main():
    p=argparse.ArgumentParser();p.add_argument('experiment');p.add_argument('--annotations');p.add_argument('--corpus');args=p.parse_args()
    folder=Path(args.experiment);exp=Experiment('rescore',{'parent_experiment':folder.name,'raw_config_sha256':sha(folder/'config.json')})
    annotations=json.loads(Path(args.annotations).read_text(encoding='utf8')) if args.annotations else None
    docs=json.loads(Path(args.corpus).read_text(encoding='utf8')) if args.corpus else None
    count=0
    for path in sorted((folder/'outputs').glob('*.json')):
        row=json.loads(path.read_text(encoding='utf8'));result={'parent_output_id':row['output_id'],'parent_output_sha256':sha(path)}
        if row.get('status')=='completed' and 'reference' in row:
            result['metrics']=transcription(row['reference'],row['prediction'])
        elif 'query' in row and annotations is not None and docs is not None:
            gold=reviewed_qrels(annotations,row['query']['query_id'],[d['document_id'] for d in docs])
            result['metrics']={s:ranking([d['document_id'] for d in row[s]['rows']],gold) for s in ['A','B','C']}
        else:continue
        exp.output(row['sample_id'],result);count+=1
    exp.finish({'rescored_outputs':count});print(exp.path)
if __name__=='__main__':main()
