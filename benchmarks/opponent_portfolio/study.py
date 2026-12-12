"""Seal the private estimates, then resume paired actions against three independent opponent settings."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor,as_completed
import math
import multiprocessing
import os
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.private_teacher.collect import replace
from benchmarks.opponent_portfolio.policy import estimate


def init(plan,queue):
    global config
    config=plan
    os.sched_setaffinity(0,queue.get())


def timeout(*_):
    raise TimeoutError('Registered case wall limit exceeded')


def work(job):
    from benchmarks.opponent_portfolio.continuation import collect
    case=config['cases'][job['case']]
    out=ROOT/config['output']
    folder=out/f"branch-{job['index']:03d}"
    folder.mkdir()
    start=time.monotonic()
    signal.signal(signal.SIGALRM,timeout)
    signal.alarm(config['branchWallSeconds'])
    try:
        game=collect(config,case,job,folder,out/'startup-slots')
        game['job']=job
        save(folder/'game.json',game)
        return dict(job=job,status=game['status'],result=game.get('result'),receipt=game['receipt'],
                    plies=len(game['log']),hash=sha(folder/'game.json'),seconds=time.monotonic()-start)
    except Exception as exc:
        save(folder/'failure.json',dict(job=job,error=repr(exc)))
        return dict(job=job,status='failed',error=repr(exc))
    finally:
        signal.alarm(0)


def compare(plan, estimates, rows):
    table=defaultdict(dict)
    failures=[]
    for r in rows:
        j=r['job']
        if r['status']!='complete':
            if r['status']!='empty restored belief':
                failures.append(r)
            continue
        c=plan['cases'][j['case']]
        y=.5 if r['result']=='1/2-1/2' else float((r['result']=='1-0')==(c['side']=='white'))
        key=(j['opponent'],j['repeat'],j['action'])
        assert key not in table[c['index']]
        table[c['index']][key]=(y,r['receipt'])
    points={s:{a:[0.,0.] for a in ('original','single','portfolio')} for s in ('release','pressure','historical')}
    panel=[]
    for i,e in enumerate(estimates):
        t=table[i]
        if len(t)!=12:
            continue
        choices={k:v['choice'] for k,v in e['arms'].items()}
        choices['original']=0
        own=plan['cases'][i]['side']
        gaps={}
        for s in points:
            gaps[s]=[]
            for rep in range(2):
                # Same initial internal state for both actions and same own reconstruction across opponents.
                assert t[s,rep,0][1]==t[s,rep,1][1]
                assert t[s,rep,0][1][own]==t['release',rep,0][1][own]
                gaps[s].append(t[s,rep,1][0]-t[s,rep,0][0])
                for arm in points[s]:
                    points[s][arm][rep]+=t[s,rep,choices[arm]][0]
        panel.append(dict(case=i,choices=choices,gaps=gaps))
    n=len(panel)
    switches=sum(r['choices']['single']!=r['choices']['portfolio'] for r in panel)
    reversals=[r['case'] for r in panel if sum(r['gaps']['pressure'])*sum(r['gaps']['release'])<0]
    consistent=[r['case'] for r in panel if all(r['gaps']['pressure'][k]*r['gaps']['release'][k]<0 for k in range(2))
                and r['gaps']['pressure'][0]*r['gaps']['pressure'][1]>0]
    times={k:sorted(e['arms'][k]['seconds'] for e in estimates)[math.ceil(.95*len(estimates))-1] for k in ('single','portfolio')}
    gate=not failures and n>=12 and switches>=3 and max(times.values())<=.18
    for ctl in ('original','single'):
        h=points['historical']
        gate=gate and sum(h['portfolio'])-sum(h[ctl])>=.0625*2*n and all(a>=b for a,b in zip(h['portfolio'],h[ctl]))
    gate=gate and all(sum(points[s]['portfolio'])>=sum(points[s]['original']) for s in ('release','pressure'))
    return dict(completedFamilies=n,switches=switches,pointsByRepeat=points,opponentReversals=reversals,
                sameReversalInBothRepeats=consistent,p95Seconds=times,panel=panel,statuses=Counter(r['status'] for r in rows),
                qualified=bool(gate),failures=failures)


def run(path):
    plan=read(path)
    out=ROOT/plan['output']
    pins={**plan['hashes'],**plan['remoteHashes']}
    payload=ROOT/plan['payload']
    for name,spec in read(payload/'package-manifest.json')['files'].items():
        p=payload/name
        assert p.resolve().is_relative_to(payload.resolve())
        pins[str(p.relative_to(ROOT))]=spec['sha256']
    def verify():
        for p,h in pins.items():
            if sha(ROOT/p)!=h:
                raise ValueError('Mismatched input '+p)
    with compute_slot(plan['id']):
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',plan)
        verify()
        save(out/'pins.json',pins)
        hw=hardware(plan)
        save(out/'hardware.json',hw)
        estimates=[estimate(c['view'],c['legal'],c['actions'],c['roots'],c['rootSeed']) for c in plan['cases']]
        save(out/'estimates.json',estimates)
        frozen=sha(out/'estimates.json')
        slots=out/'startup-slots'
        slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch()
        ctx=multiprocessing.get_context('spawn')
        queue=ctx.Queue()
        for lane in hw['lanes']:
            queue.put(lane)
        rows=[]
        with ProcessPoolExecutor(hw['workers'],mp_context=ctx,initializer=init,initargs=(plan,queue)) as pool:
            futures=[pool.submit(work,j) for j in plan['branches']]
            for f in as_completed(futures):
                rows.append(f.result())
                replace(out/'progress.json',dict(completed=len(rows),statuses=Counter(r['status'] for r in rows)))
        rows.sort(key=lambda r:r['job']['index'])
        verify()
        assert sha(out/'estimates.json')==frozen
        save(out/'rows.json',rows)
        save(out/'comparison.json',compare(plan,estimates,rows))
        if any(r['status']=='failed' for r in rows):
            raise RuntimeError('Failed branches preserved')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--plan',required=True,type=Path)
    run(ap.parse_args().plan)
