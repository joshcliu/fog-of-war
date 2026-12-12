"""One isolated fallback-knowledge arm against the frozen idle-budget parent."""
import argparse
import json
import math
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from referee import run_match
from run_depth_eval import audit_pair
from benchmarks.misty_v1_opponents.match import audit_protocol,command_for
from benchmarks.misty_idle_budget.match import audit_idle


from benchmarks.misty_fallback_knowledge.audit import audit_knowledge


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',required=True);p.add_argument('--stage',required=True)
    p.add_argument('--seed',type=int,required=True);p.add_argument('--color',choices=('black','white'),required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());assert a.arm in plan['arms'] and a.stage in plan['stageOrder']
    spec=plan[a.stage];manifest=json.loads((ROOT/plan['manifest']).read_text())
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    stem=f'{a.seed}-{a.color}'
    paths=[out/(stem+s) for s in ('-metrics.jsonl','-opponent-metrics.jsonl')]
    ids=[a.arm,'parent'];sides=[a.color,'white' if a.color=='black' else 'black']
    commands=[command_for(n,plan,manifest,a.seed+i*1000000,paths[i]) for i,n in enumerate(ids)]
    labels=[plan['bots'][n]['label'] for n in ids]
    ordered=commands if a.color=='white' else commands[::-1]
    names=labels if a.color=='white' else labels[::-1]
    (out/'commands.json').write_text(json.dumps(ordered,indent=2)+'\n')
    start=time.monotonic()
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'],
                     white_name=names[0],black_name=names[1])
    (out/(stem+'.json')).write_text(json.dumps(replay,indent=2)+'\n')
    rows=[[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else [] for path in paths]
    result=replay['result']
    score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if a.color=='white' else '0-1'))
    game=dict(arm=a.arm,seed=a.seed,color=a.color,opponent='parent',pairing='parent',candidate=a.arm,
        score=score,result=result,reason=replay['reason'],failure=replay.get('failedSide'),
        plies=len(replay['frames'])-1,seconds=time.monotonic()-start,metrics=rows[0],replay=stem+'.json')
    (out/'summary.json').write_text(json.dumps(dict(games=[game]),indent=2)+'\n')
    audit=dict(protocolErrors=[],clockAnomalies=[],candidateForfeits=0,opponentForfeits=0,
        idleBudgetActivations=0,idleBudgetRecoveries=0,privateEmergencyUses=0,guardRejections=0,shieldOverrides=0,captorOverrides=0)
    try:
        audit.update(audit_pair(out,spec['increment'],1))
        audit['initialization']=audit_protocol(replay,dict(zip(sides,rows)),
            {side:'bounded-misty' for side in sides},spec)
        from benchmarks.misty_bridge.adapter import PrivateHistory
        history=PrivateHistory(a.color=='white');seen=-1;recent=[]
        for row in rows[0]:
            while seen<row['ply']:
                seen+=1;history.accept(replay['frames'][seen][a.color])
            extra=audit_knowledge(row,history,plan['bots'][a.arm]['flags'],recent)
            recent=(recent+[row['move']])[-12:]
            audit['shieldOverrides']+=extra['shieldOverrides'];audit['captorOverrides']+=extra['captorOverrides']
            audit['privateEmergencyUses']+=extra['emergencyUsed'];audit['guardRejections']+=extra['guardRejections']
            activated,recovered=audit_idle(row)
            audit['idleBudgetActivations']+=activated;audit['idleBudgetRecoveries']+=recovered
        for row in rows[1]:audit_idle(row)
    except (AssertionError,ValueError,KeyError,TypeError) as error:
        audit['protocolErrors'].append(repr(error))
    audit['candidateEmergencyDecisions']=sum(r['source']=='emergency' for r in rows[0])
    audit['opponentEmergencyDecisions']=sum(r['source']=='emergency' for r in rows[1])
    audit['passed']=not(game['failure'] or result=='*' or audit['clockAnomalies'] or audit['protocolErrors'])
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({k:v for k,v in game.items() if k!='metrics'}),flush=True)
    if not audit['passed']:raise SystemExit('Preserved failed attempt; stop for review')


if __name__=='__main__':main()
