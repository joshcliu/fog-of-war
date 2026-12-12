"""Coordinate three sealed v8 studies with disjoint CPUs under a single resource owner."""
import json
import multiprocessing
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_sighting_preparation import study as first
from benchmarks.v8_timing_allocation import study as clocks
from benchmarks.v8_policy_alternatives import playing as policies

PANELS={'candidate':first,'clocks':clocks,'policies':policies}
field=first.field


def partition(lanes):
    flat=[cpu for lane in lanes for cpu in lane]
    if len(lanes)<len(PANELS) or len(set(flat))!=len(flat) or not all(lanes):
        raise ValueError('Three distinct CPU lane groups are required')
    return {arm:lanes[i::len(PANELS)] for i,arm in enumerate(PANELS)}


def share_slot(local,shared):
    if local.samefile(shared):return
    # Called after the lane checks and slot creation but before this panel's first
    # match is admitted. Both are empty mutex files in the same repository.
    if local.stat().st_size or shared.stat().st_size:raise ValueError('Expected empty mutex')
    link=local.with_name('global-admission-link')
    os.link(shared,link)
    os.replace(link,local)


def child(arm,plan_path,allocation,global_slot):
    p=field.read(plan_path)
    cpus={cpu for lane in allocation['lanes'] for cpu in lane}
    os.sched_setaffinity(0,cpus)
    execute=field.jobs.execute
    def run_stage(plan,path,stage,roster,lanes):
        if any(not set(lane)<=cpus for lane in lanes):
            raise ValueError('Stage tried to use another panel’s CPU')
        share_slot(ROOT/plan['output']/'slots/0',global_slot)
        return execute(plan,path,stage,roster,lanes)
    with patch.object(field.bank.shared,'hardware',return_value=allocation),patch.object(field.jobs,'execute',run_stage):
        PANELS[arm].run(p,plan_path)


def run(plan_path):
    p=field.read(plan_path)
    with field.bank.compute_slot(p['id']):
        for name,h in (p['hashes']|p['remoteHashes']).items():
            if first.grid.engine.digest(ROOT/name)!=h:raise ValueError(name)
        panels={name:ROOT/path for name,path in p['studies'].items()}
        for path in panels.values():
            spec=field.read(path)
            for dest in (ROOT/spec['output'],first.paths(spec),ROOT/'.build'/spec['id'],ROOT/'results/remote-jobs'/spec['id']):
                if dest.exists():raise FileExistsError(f'Already registered or started: {dest}')
        out=ROOT/p['output'];out.mkdir(exist_ok=False)
        field.save(out/'protocol.json',p)
        global_slot=out/'startup-slot';global_slot.touch(exist_ok=False)
        allocation=field.bank.shared.hardware(p['resources'],p['resources']['maximumWorkers'])
        assigned=partition(allocation['lanes'])
        field.save(out/'allocation.json',dict(host=allocation,panels=assigned))
        children={}
        try:
            for arm,path in panels.items():
                worker=multiprocessing.get_context('spawn').Process(target=child,name=arm,
                    args=(arm,path,dict(allocation,lanes=assigned[arm]),global_slot))
                worker.start();children[arm]=worker
        finally:
            for worker in children.values():worker.join()
        codes={arm:worker.exitcode for arm,worker in children.items()}
        logs=[f for path in panels.values() for f in (ROOT/field.read(path)['output']).glob('*/*/startup.jsonl')]
        field.save(out/'result.json',dict(exitCodes=codes,startupAudit=first.grid.audit_starts(logs,1) if logs else None))
        if len(codes)!=len(PANELS) or any(codes.values()):raise RuntimeError(str(codes))


if __name__=='__main__':run(Path(sys.argv[1]).resolve())
