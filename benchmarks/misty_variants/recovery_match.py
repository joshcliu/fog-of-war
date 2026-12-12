"""One sequential recovery-vs-upstream game under the parent compute lock."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter'),str(ROOT/'benchmarks')]
from referee import run_match
from run_depth_eval import audit_pair


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stockfish',required=True)
    p.add_argument('--seed',type=int,required=True)
    p.add_argument('--color',choices=['white','black'],required=True)
    p.add_argument('--base',type=float,required=True)
    p.add_argument('--increment',type=float,required=True)
    p.add_argument('--max-plies',type=int,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    stem=f'{a.seed}-{a.color}'
    metrics=out/(stem+'-metrics.jsonl');other_metrics=out/(stem+'-opponent-metrics.jsonl')
    candidate=[sys.executable,str(Path(__file__).with_name('recovery.py')),'--enable-recovery',
               '--seed',str(a.seed),'--stockfish',a.stockfish,'--metrics',str(metrics)]
    other=[sys.executable,str(ROOT/'benchmarks/misty_bridge/adapter.py'),
           '--seed',str(a.seed+1000000),'--stockfish',a.stockfish,'--metrics',str(other_metrics)]
    commands=[candidate,other] if a.color=='white' else [other,candidate]
    names=['Misty recovery v1','Misty v1.6'] if a.color=='white' else ['Misty v1.6','Misty recovery v1']
    (out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
    t=time.monotonic()
    replay=run_match(*commands,base=a.base,increment=a.increment,max_plies=a.max_plies,
                     white_name=names[0],black_name=names[1])
    (out/(stem+'.json')).write_text(json.dumps(replay,indent=2)+'\n')
    def rows(path):return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []
    moves=rows(metrics);opponent=rows(other_metrics)
    r=replay['result'];score=.5 if r=='1/2-1/2' else float(r==('1-0' if a.color=='white' else '0-1'))
    game=dict(seed=a.seed,color=a.color,score=score,result=r,reason=replay['reason'],
              failure=replay.get('failedSide'),plies=len(replay['frames'])-1,
              seconds=time.monotonic()-t,replay=stem+'.json',metrics=moves)
    (out/'summary.json').write_text(json.dumps({'games':[game]},indent=2)+'\n')
    audit=audit_pair(out,a.increment,1)
    audit['turnBudgetViolations']=[m['ply'] for m in moves if m['decisionSeconds']>m['turnAllowanceSeconds']+.10]
    audit['emergencies']=sum(m['decisionMode']=='private-legal-emergency' for m in moves)
    audit['unguardedPolicies']=sum(m['decisionMode']=='misty-complete-solver-unguarded' for m in moves)
    audit['recoveries']=sum(m.get('recoveryCommitted',False) for m in moves)
    if not game['failure'] and r!='*':
        for color,ms in ((a.color,moves),('black' if a.color=='white' else 'white',opponent)):
            if len(ms)!=(game['plies']+(color=='white'))//2:
                audit['clockAnomalies'].append('Missing decision telemetry for '+color)
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({k:v for k,v in game.items() if k!='metrics'}),flush=True)
    if game['failure'] or r=='*' or audit['clockAnomalies'] or audit['turnBudgetViolations']:
        raise SystemExit('Forfeit/clock/integrity gate failed; preserve this attempt')


if __name__=='__main__':main()
