"""Qualified full-path interface plus bounded consumed-transcript cost pilot."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import platform
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.contracts import run
from benchmarks.history_particles.review import audit, truth_audit
from research.history_particles import Query, HistorySampler


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for part in iter(lambda: f.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def save(path, value):
    with Path(path).open('x') as f:
        json.dump(value, f, allow_nan=False, indent=2)
        f.write('\n')


def initialize(queue):
    cpu = queue.get()
    if hasattr(os, 'sched_setaffinity'):
        os.sched_setaffinity(0, {cpu})


def pilot(job):
    folder = ROOT / job['folder']
    folder.mkdir(exist_ok=False)
    data = read(ROOT / job['private'])
    end = job['ply']
    # Intentionally copy only explicitly private fields, truncated BEFORE query
    # construction. No replay, hidden action, opponent clock, or truth is read.
    private = dict(side=data['side'], observations=data['observations'][:end + 1],
        ownMoves={p: m for p, m in data['ownMoves'].items() if int(p) <= end}, liveEndpoint=True)
    assert len(private['observations']) == end + 1
    save(folder / 'query.json', private)
    began = time.monotonic()
    sampler = HistorySampler(Query.from_private(private), job['particles'], job['seed'])
    durations = []
    while sampler.state == 'running':
        left = job['seconds'] - (time.monotonic() - began)
        if left <= 0:
            break
        step = sampler.advance(min(job['sliceSeconds'], left))
        durations.append(step['elapsed'])
        if sampler.state != 'complete':
            assert not sampler.histories()
    seconds = time.monotonic() - began
    export = sampler.export()
    save(folder / 'histories.json', export)  # Seal before independent replay audit.
    review = audit(private, export)
    save(folder / 'audit.json', review)
    row = dict(id=job['id'], case=job['case'], ply=end, seed=job['seed'],
        state=sampler.state, seconds=seconds, completedPlies=sampler.depth,
        transitions=sampler.transitions, maxSliceSeconds=max(durations, default=0.),
        slices=len(durations), cpu=sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else None, **review)
    row['elapsedPassed'] = (seconds <= job['seconds'] + .5 and row['maxSliceSeconds'] <= job['sliceSeconds'] + .5)
    save(folder / 'summary.json', row)
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = read(args.plan)
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    started = time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins = {p: sha(ROOT / p) for p in plan['hashes']}
            assert pins == plan['hashes']
            save(out / 'inputs-before.json', pins)
            save(out / 'runtime.json', dict(python=sys.version, platform=platform.platform(),
                cpus=plan['cpus'], concurrency=plan['workers'], gpu=False,
                load=os.getloadavg(), startedAt=datetime.now(timezone.utc).isoformat()))
            contracts = run(plan['contractSeed'])
            save(out / 'contracts.json', contracts)
            (out / 'pilot').mkdir(exist_ok=False)
            rows = []
            context = multiprocessing.get_context('spawn')
            cpu_queue = context.Queue()
            for cpu in plan['cpus']:
                cpu_queue.put(cpu)
            with ProcessPoolExecutor(max_workers=plan['workers'], mp_context=context,
                    initializer=initialize, initargs=(cpu_queue,)) as pool:
                futures = [pool.submit(pilot, job) for job in plan['jobs']]
                for future in as_completed(futures):
                    rows.append(future.result())
                    progress = dict(completed=len(rows), total=len(futures), passedAudits=sum(r['passed'] for r in rows))
                    temp = out / 'progress.tmp'
                    temp.write_text(json.dumps(progress))
                    temp.replace(out / 'progress.json')
            rows.sort(key=lambda r: r['id'])
            by_id = {r['id']: r for r in rows}
            # Referee truth enters only this parent-side audit after every private
            # worker has exited and every proposal file is sealed.
            for job in plan['jobs']:
                folder = ROOT / job['folder']
                evidence = truth_audit(read(folder/'query.json'), read(folder/'histories.json'),
                    read(ROOT / plan['truthReplays'][job['case']]))
                save(folder/'truth-audit.json', evidence)
                by_id[job['id']].update(evidence)
            gate = dict(mechanics=contracts['passed'] and all(r['passed'] and r['elapsedPassed'] for r in rows),
                cases=len(rows), complete=sum(r['state'] == 'complete' for r in rows),
                exhausted=sum(r['state'] == 'exhausted' for r in rows),
                incomplete=sum(r['state'] == 'running' for r in rows),
                histories=sum(r['histories'] for r in rows),
                actualEndpoints=sum(r['actualEndpointPresent'] for r in rows),
                trainedModel=False, strengthQualified=False,
                interpretation='Consumed development throughput only; no learned efficacy or game-strength gate')
            save(out / 'results.json', rows)
            save(out / 'gate.json', gate)
            after = {p: sha(ROOT / p) for p in plan['hashes']}
            save(out / 'inputs-after.json', after)
            assert after == pins
            assert gate['mechanics']
            save(out / 'terminal.json', dict(completed=True, failed=False, seconds=time.monotonic()-started,
                finishedAt=datetime.now(timezone.utc).isoformat(), provenancePassed=True))
    except BaseException as error:
        save(out / 'failure.json', dict(error=repr(error), traceback=traceback.format_exc(),
            seconds=time.monotonic()-started))
        raise


if __name__ == '__main__':
    main()
