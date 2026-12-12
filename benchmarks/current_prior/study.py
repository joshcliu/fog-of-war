"""Equivalent policy computation: qualify before matched-clock inference."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read, save, sha


def forecast(plan, case, arm, chain):
    import torch
    torch.set_num_threads(1); torch.set_num_interop_threads(1)
    from research.history_particles import Query
    from research.particle_gibbs import Sweep, export_history
    from research.particle_gibbs_prior import ModeledChess
    from research.history_expert_prior import ExpertPrior
    from research.current_prior_compact import CompactPrior
    spec = plan['cases'][case]
    private = read(ROOT/spec['query'])
    load_start = time.monotonic()
    prior = None if arm=='uniform' else (CompactPrior if arm.startswith('fast') else ExpertPrior)(ROOT/plan['models'][int(arm[-1])-1])
    load_seconds = time.monotonic()-load_start
    reference = spec['referenceActions']
    started = time.monotonic()
    model = ModeledChess(Query.from_private(private), ROOT/plan['library'], plan['cacheCapacity'], prior=prior)
    samples, sweeps = [], []
    engine = None
    seed = plan['sampleSeed'] + case*100000 + chain*10000
    while time.monotonic() - started < plan['seconds']:
        if engine is None:
            engine = Sweep(model, reference, plan['particles'], 'pgas', seed + len(samples))
        remaining = plan['seconds'] - (time.monotonic() - started)
        if remaining <= 0: break
        engine.advance(min(plan['sliceSeconds'], remaining))
        if engine.result is not None:
            item = export_history(engine.result)
            samples.append(item); sweeps.append(engine.stats())
            reference = item['actions']; engine = None
    elapsed = time.monotonic() - started
    save(ROOT/plan['output']/f'chain-{case:02}-{arm}-{chain}.json', dict(
        case=case, arm=arm, chain=chain, seed=seed, seconds=elapsed, samples=samples,
        sweeps=sweeps, pending=None if engine is None else engine.stats(),
        batches=model.batches, cacheHits=model.hits, cacheSize=len(model.cache),
        modelLoadSeconds=load_seconds,
        policy=None if prior is None else dict(calls=prior.calls,hits=prior.hits,
            inferences=prior.inferences,cacheSize=len(prior.cache),mixture=prior.mixture,
            prefixHits=getattr(prior,'prefix_hits',0),prefixCacheSize=len(getattr(prior,'prefix_cache',{}))),
        peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        affinity=sorted(os.sched_getaffinity(0)), initializedFrom=spec['referencePathId']))


def child(plan, stage, case=None, arm=None, chain=None, lane=None):
    args = [str(ROOT/plan['python']), '-B', str(Path(__file__).resolve()),
            '--plan', str(ROOT/plan['protocol']), '--stage', stage]
    label = stage
    if case is not None:
        args += ['--case', str(case)]; label += f'-{case:02}'
    if arm is not None:
        args += ['--arm', arm, '--chain', str(chain)]; label += f'-{arm}-{chain}'
    if lane: args = ['taskset', '-c', ','.join(map(str, lane)), *args]
    with (ROOT/plan['output']/f'{label}.log').open('x') as log:
        process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
        try: code = process.wait(timeout=plan['childSeconds'])
        except subprocess.TimeoutExpired:
            process.terminate()
            try: process.wait(timeout=2)
            except subprocess.TimeoutExpired: pass
            try: process.kill()
            except ProcessLookupError: pass
            process.wait(); raise
        if code: raise RuntimeError(f'{label} exited {code}; inspect preserved log')
    print('closed', label, flush=True)


def pair_case(plan, case, lane, stop):
    # Keep both arms on identical CPUs; alternate which runs first by case/chain.
    for chain in range(plan['chains']):
        arms = ['uniform','prior1','prior2','fast1','fast2']
        offset = (case+chain)%len(arms)
        arms = arms[offset:]+arms[:offset]
        for arm in arms:
            if stop.is_set(): return
            child(plan, 'forecast', case, arm, chain, lane)


def parallel(plan, hw, stage):
    stop = threading.Event()
    def worker(lane, cases):
        for case in cases:
            if stop.is_set(): return
            try:
                if stage == 'forecast': pair_case(plan, case, lane, stop)
                else: child(plan, stage, case, lane=lane)
            except BaseException:
                stop.set()
                raise
    lanes = hw['lanes']
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        futures = [pool.submit(worker, lane, list(range(len(plan['cases'])))[i::len(lanes)])
                   for i, lane in enumerate(lanes)]
        for future in futures: future.result()


def main(plan):
    out = ROOT/plan['output']
    with compute_slot(plan['id']):
        pins = {**plan['hashes'], **plan['remoteHashes']}
        for name, digest in pins.items(): assert sha(ROOT/name) == digest, name
        assert read(ROOT/plan['kernelQualification'])['passed']
        out.mkdir()
        save(out/'protocol.json', plan)
        try:
            hw = hardware(plan['resources'], min(len(plan['cases']), plan['resources']['maximumWorkers']))
            import chess
            hw.update(python=sys.version, chessVersion=chess.__version__)
            save(out/'hardware.json', hw)
            os.sched_setaffinity(0, {cpu for lane in hw['lanes'] for cpu in lane})
            child(plan, 'qualify', lane=hw['lanes'][0])
            assert read(out/'qualification.json')['passed']
            parallel(plan, hw, 'parity')
            import statistics
            parity=[read(out/f'parity-case-{i:02}.json') for i in range(len(plan['cases']))]
            speed={str(m):statistics.median(c['rows'][m]['speedup'] for c in parity) for m in range(2)}
            passed=all(c['passed'] for c in parity) and all(v>=plan['gates']['minimumMedianSpeedup'] for v in speed.values())
            save(out/'speed-review.json',dict(passed=passed,medianSpeedup=speed,
                equalityPassed=all(c['passed'] for c in parity),cases=len(parity)))
            if not passed:
                for name,digest in pins.items():assert sha(ROOT/name)==digest,name
                save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.is_file()})
                save(out/'review.json',dict(passed=False,stage='fixed-work',speed=speed,
                    playingStrength=False,defaultChanged=False,noClockComparisons=True))
                return
            parallel(plan, hw, 'forecast')
            for name, digest in pins.items(): assert sha(ROOT/name) == digest, name
            save(out/'sealed.json', {p.name: sha(p) for p in out.iterdir() if p.is_file()})
            parallel(plan, hw, 'audit')
            from benchmarks.current_prior.review import review
            save(out/'review.json', review(plan, out))
            for name, digest in pins.items(): assert sha(ROOT/name) == digest, name
        except BaseException as e:
            save(out/'failure.json', dict(error=repr(e)))
            raise


def supervise(plan):
    started = time.monotonic()
    process = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()),
        '--plan', str(ROOT/plan['protocol']), '--stage', 'main'], cwd=ROOT, start_new_session=True)
    timed_out = False
    try: code = process.wait(timeout=plan['wallSeconds'])
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGTERM)
        try: process.wait(timeout=3)
        except subprocess.TimeoutExpired: pass
        try: os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        process.wait(); code = 124
    out = ROOT/plan['output']
    if out.is_dir(): save(out/'watchdog.json', dict(seconds=time.monotonic()-started,
        timedOut=timed_out, exitCode=code, limit=plan['wallSeconds']))
    raise SystemExit(code)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('main','qualify','parity','forecast','audit'))
    parser.add_argument('--case', type=int)
    parser.add_argument('--arm', choices=('uniform','prior1','prior2','fast1','fast2'))
    parser.add_argument('--chain', type=int)
    args = parser.parse_args(); plan = read(args.plan)
    if args.stage is None: supervise(plan)
    elif args.stage == 'main': main(plan)
    else:
        os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
        cap = plan['resources']['rssGateGiB']*1024**3
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
        if args.stage == 'forecast': forecast(plan, args.case, args.arm, args.chain)
        elif args.stage == 'qualify':
            import torch
            torch.set_num_threads(1);torch.set_num_interop_threads(1)
            from benchmarks.current_prior.qualify import run
            save(ROOT/plan['output']/'qualification.json', run(plan, ROOT))
        elif args.stage == 'parity':
            import torch
            torch.set_num_threads(1);torch.set_num_interop_threads(1)
            from benchmarks.current_prior.qualify import per_case
            per_case(plan, ROOT, args.case)
        else:
            import torch
            torch.set_num_threads(1);torch.set_num_interop_threads(1)
            from benchmarks.current_prior.review import audit_case
            audit_case(plan, args.case)
