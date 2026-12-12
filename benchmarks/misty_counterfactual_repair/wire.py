"""Fresh full-history Mac wire safety; no strength result or automatic games."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(p):return json.loads(Path(p).read_text())


def wire(plan,spec,out):
    from referee import run_match
    from benchmarks.misty_tree_capacity.safety import audit
    runtime=read(ROOT/plan['manifest']);commands=[]
    for i,role in enumerate(('candidate','parent')):
        commands.append([runtime['pythonPath'],str(ROOT/'benchmarks/misty_counterfactual_repair/adapter.py'),
            *(['--reach'] if i==0 else []),'--build',str(ROOT/plan['build']),
            '--runtime',str(ROOT/plan['manifest']),'--identity',str(ROOT/plan['candidateManifest']),
            '--identity-output',str(out/(role+'-identity.json')),
            '--bounded','--king-guard','--deadline-contract','--seed',str(spec['seed']+1000000*i),
            '--stockfish',runtime['stockfish'],'--metrics',str(out/(role+'.jsonl'))])
    ordered=commands if spec['color']=='white' else commands[::-1]
    save(out/'commands.json',ordered);started=time.monotonic()
    names=['CF reach correction (Mac safety)','Frozen Idle Budget (Mac safety)']
    if spec['color']=='black':names.reverse()
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'],
        white_name=names[0],black_name=names[1])
    save(out/'replay.json',replay)
    result=replay['result']
    score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary=dict(seed=spec['seed'],color=spec['color'],stage=spec['stage'],result=result,score=score,
        failure=replay.get('failedSide'),reason=replay['reason'],plies=len(replay['frames'])-1,
        seconds=time.monotonic()-started,strengthEvidence=False,evidenceHost='macOS')
    save(out/'summary.json',summary)
    checked=dict(passed=False,summary=summary,errors=[])
    try:
        rows=[[json.loads(s) for s in (out/(role+'.jsonl')).read_text().splitlines()] for role in ('candidate','parent')]
        sides=[spec['color'],'black' if spec['color']=='white' else 'white']
        startup=audit(replay,dict(zip(sides,rows)),dict.fromkeys(sides,8192),spec)
        for i,group in enumerate(rows):
            assert group
            ident=read(out/(('candidate' if i==0 else 'parent')+'-identity.json'))
            assert ident['enabled']==(i==0)
            pins=read(ROOT/plan['candidateManifest'])['hashes'] if i==0 else runtime['nativeModuleHashes']
            assert pins[ident['nativePath']]==ident['nativeSha256']==sha(ident['nativePath'])
            assert ident['solverSha256']==sha(ident['solverPath'])
            for row in group:
                assert not row['error']
                assert row['virtualBytes']==0 and row['currentWorlds']<=262144 and len(row['roots'])<=32
                assert 'timingProfile' not in row and 'lazyMaterial' not in row
                assert row['uci']['restarts']==row['uci']['hardKills']==0
                cf=row['counterfactualReach'];assert cf['enabled']==(i==0)
                assert cf['maxCallSeconds']<=.1
                assert cf['reachCalls']==(cf['calls'] if i==0 else 0)
            assert sum(r['counterfactualReach']['calls'] for r in group)>0
        checked.update(passed=True,startup=startup,decisions=[len(r) for r in rows],
            emergencies=[sum(r['source']=='emergency' for r in group) for group in rows],
            maxTreeNodes=[max(r['treeNodes'] for r in group) for group in rows],
            maxKingWorlds=[max((r.get('kingGuard') or {}).get('worlds',0) for r in group) for group in rows],
            maxNativeCall=[max(r['counterfactualReach']['maxCallSeconds'] for r in group) for group in rows],
            nativeCalls=[sum(r['counterfactualReach']['calls'] for r in group) for group in rows],
            ordinaryPrivateHistory=True,rerooted=False,strengthEvidence=False)
    except (AssertionError,KeyError,ValueError,TypeError,OSError) as exc:checked['errors'].append(repr(exc))
    save(out/'audit.json',checked)
    if not checked['passed']:raise AssertionError('Preserved wire failure: '+repr(checked['errors']))
    return checked


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.index is not None:
        save(a.output/'result.json',wire(plan,plan['games'][a.index],a.output));return
    assert read(ROOT/plan['priorProgress'])['status']=='completed'
    assert read(ROOT/plan['priorGate'])['passed']
    with locked_job(a.plan) as job:
        results=[]
        for i,spec in enumerate(plan['games']):
            label=f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            job.record(activeGame=spec)
            job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--index',i,'--output',job.out/label],spec['wallSeconds'])
            result=read(job.out/label/'result.json');assert result['passed']
            results.append(dict(spec=spec,result=result))
            job.record(completedGames=len(results),activeGame=None)
            print(json.dumps(result['summary']),flush=True)
        normal=[g['result'] for g in results if g['spec']['stage']=='normal']
        gate=dict(allGames=len(results)==8,largerBeliefExercised=any(g['maxKingWorlds'][0]>=1000 for g in normal),
            largerTreeExercised=any(g['maxTreeNodes'][0]>=4000 for g in normal))
        save(job.out/'gate.json',dict(passed=all(gate.values()),checks=gate,results=results,
            sourcePins=len(plan['hashes']),protocolSha256=sha(a.plan),completedAt=datetime.now(timezone.utc).isoformat(),
            strengthEvidence=False,linuxValidated=False,goalComplete=False,
            next='Separate terminal audit and fresh24-game Mac screen if all safety checks pass. No automatic games.'))


if __name__=='__main__':main()
