"""Re-score preserved phase7 engineering evidence; not fresh model experiments."""
import json
from .common import ROOT,Experiment,sha
from benchmarks.metrics import fraction
def main():
    exports=[];files=[]
    for folder in sorted((ROOT/'phase7_v1/exports').iterdir()):
        paths=sorted(folder.glob('*.json'))
        if paths:exports.append(json.loads(paths[-1].read_text(encoding='utf8')));files.append({'path':str(paths[-1].relative_to(ROOT)),'sha256':sha(paths[-1])})
    exp=Experiment('engineering-rescore',{'source':'phase7 preserved records, not new calls','inputs':files})
    invocations=[i for e in exports for i in e['tables']['web_toolinvocation']]
    spans=[s for e in exports for s in e['tables']['web_span']];spanids={s['span_id'].replace('-','') for s in spans}
    mcp=[i for i in invocations if i['kind']=='mcp'];internal=[i for i in invocations if i['kind']=='tool']
    metrics={'mcp_dispatch_completed':fraction(sum(i['status']=='completed' for i in mcp),len(mcp)),
        'mcp_span_coverage':fraction(sum(str(i['span_id']).replace('-','') in spanids for i in mcp),len(mcp)),
        'internal_span_coverage':fraction(sum(str(i['span_id']).replace('-','') in spanids for i in internal),len(internal)),
        'tool_selection_accuracy':None,'argument_semantic_accuracy':None,'citation_semantic_accuracy':None,
        'reason':'No independent human labels for semantic tool selection/argument or citation entailment; schema/ID consistency not semantic accuracy'}
    pairs=[]
    for p in sorted((ROOT/'phase7_v1/raw_runs').glob('after-*/E2E-*.json')):
        d=json.loads(p.read_text(encoding='utf8'))
        if 'snapshot' not in d:continue
        ids={e['evidence_id'] for e in d['snapshot']['evidence']};reports=d['snapshot']['reports']
        if reports:
            refs=[e['evidence_id'] for e in reports[0]['content'].get('evidence',[])];pairs.extend(r in ids for r in refs)
    metrics['citation_id_exists_same_case']=fraction(sum(pairs),len(pairs))
    memories=[]
    for pattern in ['memory-*/result.json','engineering-*/interrupt-result.json','engineering-*/parse-interrupt-result.json']:
        for p in (ROOT/'phase7_v1/raw_runs').glob(pattern):
            d=json.loads(p.read_text(encoding='utf8'));memories.append(d);exp.output(d['test_id'],d)
    exp.output('engineering-metrics',metrics);exp.finish({'metrics':metrics,'notes':'includes real live/probe and explicitly synthetic injected faults; do not pool as public tool quality accuracy','memory_records':len(memories)})
    print(exp.path)
if __name__=='__main__':main()
