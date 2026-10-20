"""Apply the pre-recorded knowledge-study rule and write a fresh confirmation plan."""
import argparse
import json
from pathlib import Path
from datetime import datetime,timezone
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from summarize_match_plan import collect


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('screen',type=Path)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--selection',type=Path,required=True)
    p.add_argument('--budget-output',type=Path)
    args=p.parse_args();plan=json.loads(args.screen.read_text())
    for job in plan['jobs']:
        record=json.loads((ROOT/job['output']/'summary.json').read_text())
        assert len(record['games'])==job['games'],'Screening incomplete'
    results=collect(args.screen)
    ranked=sorted(results,key=lambda k:(-results[k]['score'],results[k]['fallbackDecisions'],results[k]['meanDecisionSeconds']))
    selected=ranked[0] if results[ranked[0]]['score']>.5 else None
    selection={'created':datetime.now(timezone.utc).isoformat(),'rule':plan['confirmation'],
               'selected':selected,'results':results,'ranked':ranked}
    args.selection.write_text(json.dumps(selection,indent=2)+'\n')
    if selected is None:print('No configuration exceeded 50%; no automatic confirmation.');return
    source=next(j for j in plan['jobs'] if j['variant']==selected)
    jobs=[]
    for seed in range(22001,22017):
        command=list(source['args']);command[command.index('--seed')+1]=str(seed)
        jobs.append({'name':f'confirmation-{selected}-{seed}','variant':selected,'seed':seed,'games':2,
                     'args':command,'output':f'results/knowledge-confirm-{selected}-{seed}'})
    args.output.write_text(json.dumps({'selection':selection,'design':'All 16 predeclared fresh seed pairs; same frozen executable, flags, clocks, and budgets as screening.','jobs':jobs},indent=2)+'\n')
    if args.budget_output:
        budget=[]
        for seed in range(23001,23005):
            command=list(source['args']);command[command.index('--seed')+1]=str(seed)
            command[command.index('--seconds')+1]='1'
            budget.append({'name':f'budget-{selected}-{seed}','variant':selected,'seed':seed,'games':2,
                           'args':command,'output':f'results/knowledge-budget-{selected}-{seed}'})
        args.budget_output.write_text(json.dumps({'design':'Four fresh paired seeds at the native default one-second search-loop ceiling; selected configuration otherwise unchanged.','jobs':budget},indent=2)+'\n')
    print('Selected',selected,'for 32 fresh confirmation games.')


if __name__=='__main__':main()
