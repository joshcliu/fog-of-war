"""Validate schedule, failure counting and the actual Mac wire launch path."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]


def checks(plan):
    from benchmarks.misty_resilience.study import schedule,summarize,select
    from benchmarks.misty_resilience.match import audit_repairs
    from benchmarks.misty_bridge.adapter import PrivateHistory
    passed=[]
    schedules=[schedule(plan,s) for s in plan['stageOrder']]
    assert [len(s) for s in schedules]==[12,12,72]
    games=[g for s in schedules for g in s]
    assert len(games)==len(set(games))==96
    assert len({seed for _,seed,_ in games})==48
    for stage in plan['stageOrder']:
        for arm in plan['arms']:
            group=[g for g in schedule(plan,stage) if g[0]==arm]
            assert len(group)==plan[stage]['gamesPerArm']
            assert all(sum(c==color for _,_,c in group)==len(group)//2 for color in ('black','white'))
    passed.append('all96 unique attempts, disjoint stages/arms, balanced paired colors')
    sample=[dict(opponent='parent',seed=i,color=c,score=1. if i<8 else 0.,failure=None)
            for i in range(12) for c in ('black','white')]
    audits=[dict(passed=True) for g in sample];attempts=[dict(returncode=0) for g in sample]
    good=summarize(sample,audits,attempts,24)
    assert good['screenPassed'] and not good['goalScoreReached']
    for partial in (sample[:-1],sample[:2]):assert not summarize(partial,audits[:len(partial)],attempts[:len(partial)],24)['screenPassed']
    for side in ('black','white'):
        bad=deepcopy(sample);bad[0]['failure']=side
        assert not summarize(bad,audits,attempts,24)['screenPassed']
    assert not summarize(sample,audits,attempts+[dict(returncode=1)],24)['cleanAudits']
    bad=deepcopy(audits);bad[0]['passed']=False
    assert not summarize(sample,bad,attempts,24)['screenPassed']
    try:summarize(sample+[sample[0]],audits,attempts,24)
    except ValueError:pass
    else:raise AssertionError('Duplicate outcome accepted')
    passed.append('partial cohorts, both-side forfeits, failed processes/audits and duplicates rejected')
    totals={n:deepcopy(good) for n in plan['selectionOrder']}
    assert select(totals,plan['selectionOrder'])=='emergency'
    totals['combined']['points']=17
    assert select(totals,plan['selectionOrder'])=='combined'
    totals['guard']['partial']=True
    assert select(totals,plan['selectionOrder']) is None
    passed.append('no early selection; locked point and tie rule')
    # Use saved real controller rows, then deliberate corruption of their new
    # telemetry. This tests integration instead of regenerating expected scores.
    prior=ROOT/'results/macos-misty-resilience-diagnostic-2026-11-03-v2'
    for name in ('emergency','guard','combined','combined-deadline'):
        report=json.loads((prior/name/'stdout.txt').read_text().splitlines()[-1])
        history=PrivateHistory(False);history.accept(report['initial']['private'])
        row=report['decision'];arm='combined' if name.startswith('combined') else name
        audit_repairs(row,history,plan['bots'][arm]['flags'])
        bad=deepcopy(row);bad['selectedBelief']='shadow'
        try:audit_repairs(bad,history,plan['bots'][arm]['flags'])
        except AssertionError:pass
        else:raise AssertionError('Unregistered shadow accepted')
    report=json.loads((prior/'emergency/stdout.txt').read_text().splitlines()[-1])
    history=PrivateHistory(False);history.accept(report['initial']['private'])
    bad=deepcopy(report['decision']);bad['privateEmergency']['scores'][0]['score']=float('nan')
    try:audit_repairs(bad,history,plan['bots']['emergency']['flags'])
    except AssertionError:pass
    else:raise AssertionError('Nonfinite emergency score accepted')
    passed.append('real candidate telemetry accepted; wrong belief and nonfinite score rejected')
    return dict(passed=True,checks=passed,strengthEvidence=False,games=0)


def wire(plan,arm,color,seed,stockfish,out):
    from referee import run_match
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_resilience.match import audit_repairs
    from benchmarks.misty_bridge.adapter import PrivateHistory
    out.mkdir(parents=True,exist_ok=False)
    metrics=[out/'candidate.jsonl',out/'parent.jsonl']
    commands=[]
    for i,name in enumerate((arm,'parent')):
        commands.append([sys.executable,str(ROOT/'benchmarks/misty_resilience/wire_probe_adapter.py'),
            '--entrypoint','candidate' if i==0 else 'parent',*plan['bots'][name]['flags'],
            '--seed',str(seed+i*1000000),'--stockfish',stockfish,'--metrics',str(metrics[i])])
    ordered=commands if color=='white' else commands[::-1]
    start=time.monotonic();replay=run_match(*ordered,base=20,increment=.2,max_plies=12)
    (out/'commands.json').write_text(json.dumps(ordered,indent=2)+'\n')
    (out/'replay.json').write_text(json.dumps(replay,indent=2)+'\n')
    assert replay['result']!='*' and not replay.get('failedSide'),replay['reason']
    rows=[[json.loads(s) for s in path.read_text().splitlines()] for path in metrics]
    sides=[color,'white' if color=='black' else 'black']
    # Preserve raw metrics. Supply only an explicitly unavailable virtual-memory
    # placeholder to the Linux-specific audit; actual RSS is monitored outside.
    audit_rows=deepcopy(rows)
    for group in audit_rows:
        for row in group:row['virtualBytes']=0
    startup=audit_protocol(replay,dict(zip(sides,audit_rows)),{s:'bounded-misty' for s in sides},dict(base=20,increment=.2))
    history=PrivateHistory(color=='white');seen=-1
    for row in rows[0]:
        while seen<row['ply']:
            seen+=1;history.accept(replay['frames'][seen][color])
        audit_repairs(row,history,plan['bots'][arm]['flags']);audit_idle(row)
    for row in rows[1]:audit_idle(row)
    return dict(passed=True,arm=arm,color=color,seed=seed,decisions=sum(map(len,rows)),
        seconds=time.monotonic()-start,startup=startup,strengthEvidence=False,
        reason=replay['reason'],virtualMemoryValidated=False,rawMetricsPreserved=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode',choices=('checks','wire'),required=True);p.add_argument('--arm')
    p.add_argument('--color');p.add_argument('--seed',type=int);p.add_argument('--stockfish')
    p.add_argument('--output',type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    result=checks(plan) if a.mode=='checks' else wire(plan,a.arm,a.color,a.seed,a.stockfish,a.output)
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
