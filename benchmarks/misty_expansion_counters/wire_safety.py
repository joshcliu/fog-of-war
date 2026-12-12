"""Fresh capped private-wire safety games on the rebuilt combined release."""
import argparse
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
    runtime=read(ROOT/plan['manifest'])
    paths=[out/'candidate.jsonl',out/'parent.jsonl'];commands=[]
    for i,arm in enumerate(('candidate','parent')):
        config=out/(arm+'-runtime.json')
        save(config,dict(arms=dict(combined=dict(build=plan['build']+'/'+arm,combined=True))))
        commands.append([runtime['pythonPath'],str(ROOT/'benchmarks/misty_expansion_counters/local_wire.py'),
            *(['--expansion-statistics'] if i==0 else []),
            '--correctness-plan',str(config),'--correctness-arm','combined',*plan['baseFlags'],
            '--seed',str(spec['seed']+1000000*i),'--stockfish',runtime['stockfish'],'--metrics',str(paths[i])])
    ordered=commands if spec['color']=='white' else commands[::-1]
    names=['Expansion statistics (Mac safety)','Combined shortcut parent (Mac safety)']
    if spec['color']=='black':names.reverse()
    save(out/'commands.json',ordered);start=time.monotonic()
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'],
        white_name=names[0],black_name=names[1]);save(out/'replay.json',replay)
    rows=[[json.loads(s) for s in path.read_text().splitlines()] if path.exists() else [] for path in paths]
    result=replay['result'];score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary=dict(seed=spec['seed'],color=spec['color'],stage=spec['stage'],result=result,score=score,
        reason=replay['reason'],failure=replay.get('failedSide'),plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start,strengthEvidence=False)
    save(out/'summary.json',summary)
    checked=dict(passed=False,errors=[],summary=summary)
    try:
        sides=[spec['color'],'black' if spec['color']=='white' else 'white']
        startup=audit(replay,dict(zip(sides,rows)),dict.fromkeys(sides,8192),spec)
        for i,group in enumerate(rows):
            assert group
            for row in group:
                assert row['uci']['restarts']==row['uci']['hardKills']==0
                assert row['virtualBytes']==0 and len(row['roots'])<=32
                assert row['catastropheShortcircuit']['enabled']
                stats=row['expansionStatistics'];assert stats['enabled']==(i==0)
                if i==1:assert stats['engines']==[]
                for s in stats['engines']:assert s[1]==s[2] and s[3]>=s[1]
        active=sum(any(s[1]>0 for s in r['expansionStatistics']['engines']) for r in rows[0])
        assert active>0,'No committed expansion in candidate game'
        checked.update(passed=True,startup=startup,decisions=[len(g) for g in rows],
            expansionActiveDecisions=active,
            emergencies=[sum(r['source']=='emergency' for r in g) for g in rows],
            incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in g) for g in rows],
            ordinaryPrivateHistory=True,rerooted=False,strengthEvidence=False)
    except (AssertionError,KeyError,ValueError,TypeError) as exc:checked['errors'].append(repr(exc))
    save(out/'audit.json',checked)
    assert checked['passed'],'Wire failure preserved: '+repr(checked['errors'])
    return checked


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.index is not None:
        save(a.output/'result.json',wire(plan,plan['games'][a.index],a.output));return
    with locked_job(a.plan) as job:
        assert read(ROOT/plan['prerequisite'])['passed']
        specs=plan['games'];assert len(specs)==8
        assert all(sum(s['stage']==stage and s['color']==color for s in specs)==2
            for stage in ('short','normal') for color in ('white','black'))
        completed=[]
        for i,spec in enumerate(specs):
            label=f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            folder=job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--index',i,'--output',job.out/label],spec['wallSeconds'])
            result=read(folder/'result.json');completed.append(result)
            job.record(completedGames=len(completed),safetyPoints=sum(g['summary']['score'] for g in completed),
                failures=sum(bool(g['summary']['failure']) for g in completed))
        save(job.out/'gate.json',dict(passed=True,games=completed,completedGames=8,
            protocolSha256=sha(a.plan),sourcePins=len(plan['hashes']),newGames=8,
            strengthEvidence=False,linuxValidated=False,defaultChanged=False,
            next='Independent replay/provenance audit and separate preregistered24game parent comparison before selection.'))


if __name__=='__main__':main()
