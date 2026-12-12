"""Fresh capped Mac games with ordinary history updates, never re-rooted."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(path):return json.loads(Path(path).read_text())


def wire(plan,spec,out):
    from referee import run_match
    from benchmarks.misty_tree_capacity.safety import audit
    manifest=read(ROOT/plan['manifest'])
    paths=[out/'candidate.jsonl',out/'parent.jsonl'];commands=[]
    for i,(arm,path) in enumerate(zip(('shortcut','parent'),paths)):
        commands.append([manifest['pythonPath'],str(ROOT/'benchmarks/misty_catastrophe_shortcircuit/local_wire.py'),
            '--arm',arm,'--bounded','--king-guard','--deadline-contract',
            '--seed',str(spec['seed']+1000000*i),'--stockfish',manifest['stockfish'],'--metrics',str(path)])
    ordered=commands if spec['color']=='white' else commands[::-1]
    names=['Catastrophe shortcut (Mac safety)','Frozen Idle Budget (Mac safety)']
    names=names if spec['color']=='white' else names[::-1]
    save(out/'commands.json',ordered);start=time.monotonic()
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'],
        white_name=names[0],black_name=names[1])
    save(out/'replay.json',replay)
    rows=[[json.loads(s) for s in p.read_text().splitlines()] if p.exists() else [] for p in paths]
    sides=[spec['color'],'black' if spec['color']=='white' else 'white']
    result=replay['result'];score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary=dict(seed=spec['seed'],color=spec['color'],stage=spec['stage'],result=result,score=score,
        reason=replay['reason'],failure=replay.get('failedSide'),plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start,strengthEvidence=False)
    save(out/'summary.json',summary)
    checked=dict(passed=False,errors=[],summary=summary)
    try:
        startup=audit(replay,dict(zip(sides,rows)),dict.fromkeys(sides,8192),spec)
        for i,group in enumerate(rows):
            assert group
            for row in group:
                assert 'timingProfile' not in row and row['virtualBytes']==0
                assert row['uci']['restarts']==row['uci']['hardKills']==0
                if i==0:assert row['catastropheShortcircuit']['enabled'] is True
                else:assert 'catastropheShortcircuit' not in row
                assert len(row['roots'])<=32
        checked.update(passed=True,startup=startup,decisions=[len(g) for g in rows],
            emergencies=[sum(r['source']=='emergency' for r in g) for g in rows],
            incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in g) for g in rows],
            maxCurrentWorlds=[max(r['currentWorlds'] for r in g) for g in rows],
            maxKingSampleWorlds=[max((r.get('kingGuard') or {}).get('worlds',0) for r in g) for g in rows],
            catastropheCompleted=[sum(k['name']=='_catastrophe_prune' and k['completed'] for r in g for k in r['guards']) for g in rows],
            catastropheSeconds=[sum(k['seconds'] for r in g for k in r['guards'] if k['name']=='_catastrophe_prune') for g in rows],
            ordinaryPrivateHistory=True,rerooted=False,strengthEvidence=False)
    except (AssertionError,KeyError,ValueError,TypeError) as exc:
        checked['errors'].append(repr(exc))
    save(out/'audit.json',checked)
    if not checked['passed']:raise AssertionError('Wire failure preserved: '+repr(checked['errors']))
    return checked


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.index is not None:
        save(a.output/'result.json',wire(plan,plan['games'][a.index],a.output));return
    with locked_job(a.plan) as job:
        for prerequisite in plan['prerequisites']:assert read(ROOT/prerequisite)['passed']
        games=[]
        for i,spec in enumerate(plan['games']):
            label=f"{spec['stage']}-{spec['seed']}-{spec['color']}";folder=job.out/label
            job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--index',i,'--output',folder],spec['wallSeconds'])
            result=read(folder/'result.json');assert result['passed'];games.append(dict(spec=spec,result=result))
            job.record(completedGames=len(games));print(json.dumps(dict(spec=spec,summary=result['summary'])),flush=True)
        normal=[g['result'] for g in games if g['spec']['stage']=='normal']
        # Require the wire checks to reach larger live beliefs, not only the
        # at-most-32-board proxy used in the initial cost diagnostic.
        activation=any(g['maxKingSampleWorlds'][0]>=1000 for g in normal)
        gates=dict(allGames=len(games)==8,largerBeliefExercised=activation,
            catastropheUsedEveryGame=all(g['result']['catastropheCompleted'][0]>0 for g in games))
        save(job.out/'gate.json',dict(passed=all(gates.values()),checks=gates,games=games,
            sourcePins=len(plan['hashes']),protocolSha256=sha(a.plan),completedAt=datetime.now(timezone.utc).isoformat(),
            strengthEvidence=False,linuxValidated=False,
            next='Separate Linux preflight after source ownership release; no strength admission or combination with live timing cohort.'))
        job.record(safetyGatePassed=all(gates.values()))


if __name__=='__main__':main()
