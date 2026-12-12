"""Matched conditional development trial for completed belief exhaustion."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import multiprocessing
import os
from pathlib import Path
import signal
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.private_teacher.collect import replace


def init(plan, queue):
    global worker_plan, model
    os.sched_setaffinity(0, queue.get())
    import torch
    from research.selfplay.bot import load
    torch.set_num_threads(1)
    worker_plan = plan
    model = load(ROOT/plan['model'])


def timeout(*_):
    raise TimeoutError('Registered per-branch wall limit exceeded')


def branch(case):
    from benchmarks.emergency_handoff.continuation import play
    out = ROOT/worker_plan['output']
    folder = out/f"branch-{case['index']:03d}"
    folder.mkdir()
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(worker_plan['branchWallSeconds'])
    start = time.monotonic()
    try:
        result = play(worker_plan, case, folder, model, out/'startup-slots')
        save(folder/'game.json', result)
        return dict(spec=case,status=result['status'],result=result.get('result'),
                    restore=result['restore'],plies=len(result['moves']),seconds=time.monotonic()-start,
                    cpus=sorted(os.sched_getaffinity(0)),sha256=sha(folder/'game.json'))
    except Exception as exc:
        save(folder/'failure.json',dict(spec=case,error=repr(exc)))
        return dict(spec=case,status='failed',error=repr(exc))
    finally:
        signal.alarm(0)


def score(result, side):
    if result == '1/2-1/2':
        return .5
    assert result in ('1-0','0-1')
    return float((result == '1-0') == (side == 'white'))


def compare(plan, rows):
    groups = defaultdict(dict)
    families = defaultdict(list)
    points = Counter()
    for r in rows:
        c = r['spec']
        assert c['arm'] not in groups[c['parent'],c['repeat']]
        groups[c['parent'],c['repeat']][c['arm']] = r
        if r['status'] == 'complete':
            points[c['arm']] += score(r['result'], c['side'])
    matched = True
    for (parent, repeat), group in sorted(groups.items()):
        if len(group)!=3 or any(r['status']!='complete' for r in group.values()):
            continue
        seals = {(r['restore']['worlds'],r['restore']['history'],r['restore']['updates'])
                 for r in group.values()}
        if len(seals) != 1:
            matched = False
            continue
        families[parent].append({a:score(r['result'],r['spec']['side']) for a,r in group.items()})
    full = {p:x for p,x in families.items() if len(x)==2}
    margins = {arm: [sum(x[rep][arm]-x[rep]['lexical'] for x in full.values())/len(full)
                     for rep in range(2)] for arm in ('capture','student')} if full else {}
    clean = len(rows)==len(plan['branches']) and matched and all(r['status'] in ('complete','cold opponent empty') for r in rows)
    eligible = [a for a,m in margins.items() if clean and len(full)>=10 and min(m)>=0 and sum(m)/2>=.125]
    winner = max(eligible,key=lambda a:(sum(margins[a]),a=='capture')) if eligible else None
    return dict(completed=Counter(r['spec']['arm'] for r in rows if r['status']=='complete'),
                points=points,statuses=Counter(r['status'] for r in rows),matchedRestore=matched,
                completeFamilies=sorted(full),pairedMarginsByRepeat=margins,developmentEligible=winner,
                failures=[r for r in rows if r['status']=='failed'])


def run(path):
    plan = read(path)
    out = ROOT/plan['output']
    pins = {**plan['hashes'], **plan['remoteHashes']}
    payload = ROOT/plan['payload']
    for name,entry in read(payload/'package-manifest.json')['files'].items():
        target = payload/name
        assert target.resolve().is_relative_to(payload.resolve())
        pins[str(target.relative_to(ROOT))] = entry['sha256']
    def verify():
        for p,h in pins.items():
            if sha(ROOT/p)!=h:
                raise ValueError('Input hash mismatch: '+p)
    with compute_slot(plan['id']):
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',plan)
        verify()
        save(out/'input-pins.json',pins)
        hw = hardware(plan)
        save(out/'hardware.json',hw)
        slots=out/'startup-slots'
        slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch(exist_ok=False)
        ctx=multiprocessing.get_context('spawn')
        queue=ctx.Queue()
        for lane in hw['lanes']:
            queue.put(lane)
        rows=[]
        with ProcessPoolExecutor(hw['workers'],mp_context=ctx,initializer=init,initargs=(plan,queue)) as pool:
            futures=[pool.submit(branch,c) for c in plan['branches']]
            for f in as_completed(futures):
                rows.append(f.result())
                replace(out/'progress.json',dict(finished=len(rows),statuses=Counter(r['status'] for r in rows)))
        rows.sort(key=lambda r:r['spec']['index'])
        verify()
        save(out/'results.json',rows)
        save(out/'comparison.json',compare(plan,rows))
        if any(r['status']=='failed' for r in rows):
            raise RuntimeError('Branch failures retained; no advancement')


if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--plan',type=Path,required=True)
    run(ap.parse_args().plan)
