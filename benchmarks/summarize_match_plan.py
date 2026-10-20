"""Aggregate complete games from an interleaved match plan."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from benchmarks.reference_match import summary


def collect(plan_path):
    plan=json.loads(plan_path.read_text());variants={}
    for job in plan['jobs']:
        path=ROOT/job['output']/'summary.json'
        if not path.exists():continue
        batch=json.loads(path.read_text())
        variants.setdefault(job['variant'],[]).extend(batch['games'])
    result={}
    for name,games in variants.items():
        rows=[m for g in games for m in g['metrics']]
        result[name]={**summary(games),
            'decisions':len(rows),'fallbackDecisions':sum(m.get('fallback',False) for m in rows),
            'modelRecoveries':sum(max((m.get('modelRecoveries',0) for m in g['metrics']),default=0) for g in games),
            'modelResets':sum(max((m.get('modelResets',0) for m in g['metrics']),default=0) for g in games),
            'threatReductions':sum(max((m.get('threatReductions',0) for m in g['metrics']),default=0) for g in games),
            'threatAborts':sum(max((m.get('threatAborts',0) for m in g['metrics']),default=0) for g in games),
            'continuationOverrides':sum(m.get('continuationOverride',False) for m in rows),
            'continuationAudits':sum('continuationWorlds' in m for m in rows),
            'continuationAborts':sum(m.get('continuationAborted',False) for m in rows),
            'continuationGateChecks':sum('continuationRiskWorlds' in m for m in rows),
            'continuationGateRejected':sum(m.get('continuationGateRejected',False) for m in rows),
            'continuationGateAborts':sum(m.get('continuationGateAborted',False) for m in rows),
            'meanContinuationSeconds':sum(m.get('continuationSeconds',0) for m in rows)/max(1,len(rows)),
            'maxContinuationSeconds':max((m.get('continuationSeconds',0) for m in rows),default=0),
            'maxDecisionSeconds':max((m.get('decisionSeconds',0) for m in rows),default=0),
            'meanDecisionSeconds':sum(m.get('decisionSeconds',0) for m in rows)/max(1,len(rows)),
            'candidateFailures':sum(g['failure']==g['color'] for g in games),
            'opponentFailures':sum(g['failure'] is not None and g['failure']!=g['color'] for g in games),
        }
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('plan',type=Path);p.add_argument('--output',type=Path)
    args=p.parse_args();text=json.dumps(collect(args.plan),indent=2)+'\n'
    if args.output:args.output.write_text(text)
    print(text)
