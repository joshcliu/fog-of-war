"""Remote qualification of a continuous, weighted path-completion component."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
import os
from pathlib import Path
import resource
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.weighted_belief.study import generated, events, special
from benchmarks.weighted_belief import reference as ref
from benchmarks.weighted_frontier.native import Frontier
from benchmarks.frontier_bridge.native import Bridge
from benchmarks.frontier_bridge.reference import expected_partition, verify_trial


def fingerprint(n): return dict(stats=n.stats(), bounds=n.bounds(), frontier=n.frontier_stats(), snapshot=n.snapshot())


def next_trial(s, sliced=False):
    boundaries = 0
    while not s.state()['ready']:
        before = s.state(); s.advance(0.); assert s.state() == before
        s.advance(5., work=1 if sliced else None); boundaries += 1
    row = s.take(); assert row is not None and s.take() is None
    return row, boundaries


def run_case(plan, index, model):
    out = ROOT/plan['output']; case = read(out/'cases.json')[index]
    odds = read(ROOT/plan['odds']); head = read(ROOT/plan['head'])['weights']
    gold = ref.initial(case['fen'], case.get('repetitions', ''))
    for ev in case['events']: gold = ref.step(gold, ev, case['side'], model, odds, head)
    results = []
    cache = {}
    for mode in ('fresh', 'partial', 'overlap', 'complete'):
        with Frontier(out/'bridge.so', case['fen'], case['side'], model, ROOT/plan['odds'], ROOT/plan['head'],
                      repetitions=case.get('repetitions', ''), capacity=plan['capacity']) as n:
            for ev in case['events']: n.append(**ev)
            if mode == 'partial': n.advance(10., work=plan['partialServices'], schedule=5)
            scale = 1.
            if mode == 'overlap':
                n.advance(10., work=2, schedule=5)
                n.add_seed(case['fen'], .5, case.get('repetitions', '')); scale = 1.5
            if mode == 'complete':
                while n.pending(): n.advance(5., schedule=5)
            before = fingerprint(n)
            prefix = f"case-{index:02}-m{model}-{mode}"
            if before['bounds']['upper'] == 0:
                assert not gold
                with Bridge(n, plan['sampleSeed'] + index) as b:
                    try: b.advance(2.)
                    except RuntimeError as e: assert 'no remaining mass' in str(e)
                    else: raise AssertionError('contradiction was sampled as a board')
                results.append(dict(mode=mode, empty=True)); continue
            seed = plan['sampleSeed'] + 100*index + 10*model
            with Bridge(n, seed) as full, Bridge(n, seed) as sliced:
                first = []; boundaries = 0
                for k in range(plan['resumeTrials']):
                    a, _ = next_trial(full); b, count = next_trial(sliced, True)
                    assert a == b, (index, model, mode, k)
                    first.append(a); boundaries += count
                parts = full.partition()
                target = {k:v*scale for k,v in gold.items()}
                ref.compare(expected_partition(parts, case, model, odds, head), target)
                sums = defaultdict(float); weights = []; valid = 0
                with gzip.open(out/(prefix+'.jsonl.gz'), 'xt') as handle:
                    for k in range(plan['trials']):
                        row = first[k] if k < len(first) else next_trial(full)[0]
                        assert row['trial'] == k
                        key, weight = verify_trial(row, parts, case, model, odds, head, cache)
                        weights.append(weight)
                        if weight: sums[key] += weight; valid += 1
                        handle.write(json.dumps(row)+'\n')
                upper = math.fsum(p['mass'] for p in parts)
                # Fixed-N estimator check, not a certificate on a self-normalized posterior.
                tolerance = upper*math.sqrt(math.log(2*(len(gold)+1)/plan['perCaseAlpha'])/(2*plan['trials']))
                mass_error = abs(math.fsum(weights)/plan['trials']-math.fsum(target.values()))
                component_error = max((abs(sums[k]/plan['trials']-v) for k,v in target.items()), default=0.)
                assert sums.keys() <= gold.keys()
                assert mass_error <= tolerance and component_error <= tolerance, (mass_error, component_error, tolerance)
                record = dict(mode=mode, empty=False, parts=parts, scale=scale, beforeStats=before['stats'], bounds=before['bounds'],
                    valid=valid, trials=plan['trials'], resumeBoundaries=boundaries, massError=mass_error,
                    maxComponentError=component_error, tolerance=tolerance, state=full.state(),
                    distinct=len(sums), ess=math.fsum(weights)**2/math.fsum(w*w for w in weights) if valid else 0.)
                save(out/(prefix+'.json'), record); results.append(record)
            assert fingerprint(n) == before, 'sampler mutated exact frontier'
            with Bridge(n, seed) as stale:
                n.append(case['events'][-1]['view'], '', True)
                try: stale.advance(.1)
                except RuntimeError as e: assert 'stale endpoint' in str(e)
                else: raise AssertionError('stale frontier accepted')
    return dict(case=index, model=model, checks=results)


def main(path):
    plan = read(path); out = ROOT/plan['output']
    with compute_slot(plan['id']):
        pins = {**plan['hashes'], **plan.get('remoteHashes', {})}
        for p, h in pins.items(): assert sha(ROOT/p) == h, p
        out.mkdir(); save(out/'protocol.json', plan)
        try:
            hw = hardware(plan['resources'], plan['resources']['maximumWorkers']); save(out/'hardware.json', hw)
            os.sched_setaffinity(0, {c for l in hw['lanes'] for c in l})
            cmd = ['c++','-std=c++17','-O3','-shared','-fPIC',str(ROOT/'benchmarks/frontier_bridge/kernel.cpp'),'-o',str(out/'bridge.so')]
            with (out/'build.log').open('x') as log: subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
            save(out/'build.json', dict(command=cmd, binarySha256=sha(out/'bridge.so')))
            cases = []
            for seed in plan['seeds']:
                records = generated(seed, plan['plies'])
                for side in (True, False): cases.append(dict(id=f'{seed}-{side}',fen=FowBoard().fen(),side=side,events=events(records,side)))
            for original in plan['special']:
                spec = dict(original)
                if spec.get('warmup'):
                    b = FowBoard(spec['fen']); reps = {ref.canonical(b,False):1}
                    for move in spec['warmup']:
                        b.push_uci(move); key = ref.canonical(b,False); reps[key] = reps.get(key,0)+1
                    spec['fen'] = ref.canonical(b); spec['repetitions'] = ref.encode(reps)
                cases.append(dict(**spec, events=special(spec['fen'],spec['moves'],spec['side'])))
            save(out/'cases.json', cases)
            tasks = [(i,m) for i in range(len(cases)) for m in (0,1)]; stop = threading.Event(); receipts = []
            def worker(lane, chunk):
                values = []
                for i, m in chunk:
                    if stop.is_set(): break
                    dest = out/f'result-{i:02}-m{m}.json'
                    cmd = ['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',str(Path(__file__).resolve()),'--plan',str(path),'--case',str(i),'--model',str(m)]
                    try:
                        with dest.with_suffix('.log').open('x') as log: subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=plan['caseSeconds'],check=True)
                    except BaseException: stop.set(); raise
                    values.append(read(dest)); print('closed',i,m,flush=True)
                return values
            workers = len(hw['lanes'])
            with ThreadPoolExecutor(max_workers=workers) as pool:
                fs = [pool.submit(worker,lane,tasks[i::workers]) for i,lane in enumerate(hw['lanes'])]
                for f in fs: receipts.extend(f.result())
            assert len(receipts) == len(tasks)
            for p, h in pins.items(): assert sha(ROOT/p) == h, p
            save(out/'sealed.json', {p.name:sha(p) for p in out.iterdir() if p.is_file()})
            from benchmarks.frontier_bridge.review import review
            save(out/'review.json', review(path))
        except BaseException as e: save(out/'failure.json', dict(error=repr(e))); raise


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--case',type=int);p.add_argument('--model',type=int)
    a=p.parse_args()
    if a.case is None: main(a.plan.resolve())
    else:
        plan=read(a.plan); cap=plan['resources']['rssGateGiB']*1024**3;resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        start=time.monotonic();r=run_case(plan,a.case,a.model)
        r.update(elapsed=time.monotonic()-start,affinity=sorted(os.sched_getaffinity(0)),peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        save(ROOT/plan['output']/f'result-{a.case:02}-m{a.model}.json',r)
