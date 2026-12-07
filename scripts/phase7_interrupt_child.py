"""Controlled worker crash checkpoint probe; planner is a labeled test stub."""
import argparse,os,sys,time,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
import django
django.setup()
from web.models.scamcheck import InvestigationJob
from web.scamcheck import internal_tools
from web.scamcheck.agent import Investigation
from langchain_core.messages import AIMessage
parser=argparse.ArgumentParser();parser.add_argument('--job',required=True);parser.add_argument('--marker',required=True);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
job=InvestigationJob.objects.get(pk=args.job);original=internal_tools.execute
def execute(case,name,arguments):
    if name=='classify_scenario' and not args.resume:
        Path(args.marker).write_text('first tool committed; second blocked before execution')
        time.sleep(120)
    return original(case,name,arguments)
replies=[{'messages':[AIMessage(content=json.dumps({'actions':[{'name':'extract_entities','arguments':{}},{'name':'classify_scenario','arguments':{}}]}))]},
         {'messages':[AIMessage(content='{"finish":true}')]}]
if args.resume:replies=[{'messages':[AIMessage(content='{"finish":true}')]}]
with patch('web.scamcheck.agent.MemoryGraph.create_app') as model,patch('web.scamcheck.internal_tools.execute',side_effect=execute):
    model.return_value.invoke.side_effect=replies
    report=Investigation(job).run()
job.result=report;job.status='completed';job.save()
