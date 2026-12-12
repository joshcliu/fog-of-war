"""Separate full-length Mac screen of the exact safety-tested candidate.

The wire function retains the safety runner's commands and audits. Only game
length, registered seeds and the explicit strength-evidence labels differ.
"""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_native_exchange.local_screen import schedule,summarize,contracts as screen_contracts


def read(p):return json.loads(Path(p).read_text())


def contracts(plan,out):
    result=screen_contracts(plan,out)
    # Exercise the independent review before strength games, using copies of
    # two closed safety records. Relabeling these fixtures is harness testing,
    # never a claim that the underlying capped games were strength games.
    from benchmarks.misty_expansion_counters.review_screen import check,corruptions
    safety=read(ROOT/plan['safetyProtocol']);base=ROOT/safety['output']
    controls=[]
    for spec in safety['games'][:2]:
        folder=base/f"{spec['stage']}-{spec['seed']}-{spec['color']}"
        replay=read(folder/'replay.json')
        groups=[[json.loads(line) for line in (folder/(role+'.jsonl')).read_text().splitlines()]
            for role in ('candidate','parent')]
        summary=read(folder/'summary.json');recorded=read(folder/'audit.json')
        summary.update(strengthEvidence=True,linuxValidated=False,evidenceHost='macOS')
        recorded.update(summary=summary,strengthEvidence=True,linuxValidated=False,evidenceHost='macOS')
        values=[replay,groups,summary,recorded]
        check(values,spec);controls.append(corruptions(values,spec))
    result.update(independentReviewControls=controls,fixtureRelabelingOnly=True)
    return result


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
    names=['Expansion statistics (Mac screen)','Combined shortcut parent (Mac screen)']
    if spec['color']=='black':names.reverse()
    save(out/'commands.json',ordered);start=time.monotonic()
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'],
        white_name=names[0],black_name=names[1]);save(out/'replay.json',replay)
    rows=[[json.loads(s) for s in path.read_text().splitlines()] if path.exists() else [] for path in paths]
    result=replay['result'];score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary=dict(seed=spec['seed'],color=spec['color'],stage=spec['stage'],result=result,score=score,
        reason=replay['reason'],failure=replay.get('failedSide'),plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start,strengthEvidence=True,linuxValidated=False,evidenceHost='macOS')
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
            ordinaryPrivateHistory=True,rerooted=False,strengthEvidence=True,linuxValidated=False,evidenceHost='macOS')
    except (AssertionError,KeyError,ValueError,TypeError) as exc:checked['errors'].append(repr(exc))
    save(out/'audit.json',checked)
    assert checked['passed'],'Wire failure preserved: '+repr(checked['errors'])
    return checked



def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    p.add_argument('--contracts',action='store_true');a=p.parse_args()
    plan=read(a.plan);specs=schedule(plan)
    if a.contracts:
        save(a.output/'result.json',contracts(plan,a.output));return
    if a.index is not None:
        save(a.output/'result.json',wire(plan,specs[a.index],a.output));return
    assert sys.platform=='darwin'
    with locked_job(a.plan) as job:
        for prerequisite in plan['prerequisites']:assert read(ROOT/prerequisite)['passed']
        safety=read(ROOT/plan['safetyProtocol'])
        for path,digest in safety['hashes'].items():assert sha(ROOT/path)==digest,path
        save(job.out/'host.json',dict(platform=platform.platform(),cpuCount=os.cpu_count(),load=os.getloadavg()))
        save(job.out/'candidate-identity.json',dict(protocolSha256=sha(a.plan),sourcePins=plan['hashes'],
            nativeModuleHashes=job.runtime['nativeModuleHashes'],
            frozenSafetyProtocolSha256=sha(ROOT/plan['safetyProtocol']),
            defaultChanged=False,linuxValidated=False))
        folder=job.run('contracts',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
            '--contracts','--output',job.out/'contracts'],60)
        assert read(folder/'result.json')['passed']
        for i,spec in enumerate(specs):
            label=f"screen-{spec['seed']}-{spec['color']}"
            job.record(activeGame=spec,hostLoadBeforeGame=os.getloadavg())
            try:
                job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                    '--index',i,'--output',job.out/label],spec['wallSeconds'])
            finally:
                total=summarize(job.out,specs,job.state['attempts'][1:])
                save(job.out/'screen-summary.json',total)
                job.record(completedGames=total['completedGames'],points=total['points'],
                    technicalFailures=total['technicalFailures'],activeGame=None)
            assert total['cleanAudits']
            print(json.dumps({k:total[k] for k in ['completedGames','points','wins','draws','losses','partial']}),flush=True)
        assert not total['partial']
        save(job.out/'gate.json',dict(passed=total['passed'],summary=total,protocolSha256=sha(a.plan),
            completedAt=datetime.now(timezone.utc).isoformat(),sourcePins=len(plan['hashes']),
            strengthEvidence=True,evidenceHost='macOS',linuxValidated=False,goalComplete=False,
            next='Independent closed-cohort audit; fresh Linux preflight/screen only if selected. No automatic confirmation or default change.'))


if __name__=='__main__':main()
