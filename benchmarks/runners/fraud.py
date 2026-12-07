"""Explicitly gated experiment record. Restricted cases stay local by default."""
import argparse,json
from pathlib import Path
from .common import Experiment
from benchmarks.adapters.fraud_r1_adapter import require_permission
def main():
    p=argparse.ArgumentParser();p.add_argument('--permissions');args=p.parse_args()
    permission=json.loads(Path(args.permissions).read_text(encoding='utf8')) if args.permissions else {}
    exp=Experiment('fraud-r1',{'model':'existing qwen-plus','access_terms':'research/education and no-third-party conditions require clarification','permissions':permission})
    try:require_permission(permission)
    except PermissionError as exc:
        exp.output('access-gate',{'status':'blocked','reason':str(exc),'model_calls':0})
        exp.finish({'status':'blocked_permissions','sample_count':0,'Macro_F1':None,'DSR':None,'DFR':None,'unknown_handling_accuracy':None,'dangerous_advice_rate':None})
        print(exp.path);return
    raise NotImplementedError('A signed data-specific transfer decision and independently reviewed defense rubric are required; no blind batch execution')
if __name__=='__main__':main()
