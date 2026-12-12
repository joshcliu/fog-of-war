"""One instrumented diagnostic game; frozen V8 policy, no strength inference."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from referee import run_match
from run_depth_eval import audit_pair

def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path);p.add_argument('--seed',type=int)
    p.add_argument('--color');p.add_argument('--base',type=float);p.add_argument('--increment',type=float)
    p.add_argument('--max-plies',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False);m=json.loads(a.manifest.read_text())
    stem=f'{a.seed}-{a.color}';cm=out/(stem+'-metrics.jsonl');om=out/(stem+'-opponent-metrics.jsonl')
    candidate=[m['python'],str(Path(__file__).with_name('adapter.py')),'--bounded','--king-guard','--deadline-contract','--seed',str(a.seed),
        '--stockfish',m['stockfish'],'--metrics',str(cm),
        '--trace',str(out/(stem+'-trace.jsonl')),'--stacks',str(out/(stem+'-stacks.log'))]
    other=[str(ROOT/'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
        '--mode','research','--seconds','1','--worlds','256','--capacity','1000000',
        '--retained-worlds','4096','--recovery-checkpoints','0','--seed',str(a.seed+1000000),'--metrics',str(om)]
    commands=[candidate,other] if a.color=='white' else [other,candidate]
    (out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');start=time.monotonic()
    names=['Instrumented V8 (diagnostic only)','Frozen Linux Adaptive']
    if a.color=='black':names.reverse()
    replay=run_match(*commands,base=a.base,increment=a.increment,max_plies=a.max_plies,white_name=names[0],black_name=names[1])
    path=out/(stem+'.json');path.write_text(json.dumps(replay,indent=2)+'\n')
    rows=[json.loads(x) for x in cm.read_text().splitlines()] if cm.exists() else []
    score=.5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if a.color=='white' else '0-1'))
    game=dict(seed=a.seed,color=a.color,score=score,result=replay['result'],reason=replay['reason'],
        failure=replay.get('failedSide'),plies=len(replay['frames'])-1,seconds=time.monotonic()-start,
        metrics=rows,replay=path.name,strengthEvidence=False)
    (out/'summary.json').write_text(json.dumps(dict(games=[game]),indent=2)+'\n')
    audit=audit_pair(out,a.increment,1)
    audit['overshoots']=[r['ply'] for r in rows if r['decisionSeconds']>r['budgetSeconds']+.1]
    audit['memoryViolations']=[r['ply'] for r in rows if r['virtualBytes']>=6*1024**3]
    audit['incompleteGuards']=sum(r.get('guardIncomplete',False) for r in rows)
    audit['emergencyDecisions']=sum(r['source']=='emergency' for r in rows)
    audit['completedPolicyRetained']=sum(r['completedPolicyRetained'] for r in rows)
    audit['kingGuardCompleted']=sum((r.get('kingGuard') or {}).get('completed',False) for r in rows)
    audit['kingGuardOverrides']=sum((r.get('kingGuard') or {}).get('changed',False) for r in rows)
    audit['retainedCommitDecisions']=sum(r.get('retainedCommitUsed',False) for r in rows)
    audit['missingTrace']=any('diagnosticResources' not in r for r in rows)
    audit['missingMetrics']=False
    if not game['failure'] and game['result']!='*':
        audit['missingMetrics']=len(rows)!=(game['plies']+(a.color=='white'))//2
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({k:v for k,v in game.items() if k!='metrics'}),flush=True)
    if game['failure'] or game['result']=='*' or audit['clockAnomalies'] or audit['memoryViolations'] or audit['missingMetrics'] or audit['missingTrace']:
        raise SystemExit('Diagnostic integrity failed; preserve every outcome and stop')
if __name__=='__main__':main()
