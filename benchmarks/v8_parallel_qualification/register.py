"""Resource-only amendment for three unplayed studies; keep their individual protocol bytes."""
import json
from pathlib import Path
from benchmarks.v8_sighting_preparation import register as first
from benchmarks.v8_timing_allocation import register as clocks
from benchmarks.v8_policy_alternatives import register as policies

ROOT=first.ROOT
JOB='sketch5-v8-parallel-qualification-2026-11-24-v1'
TARGET=first.openings.PLANS/(JOB+'.json')
STUDIES={'candidate':first.PLAN,'clocks':clocks.PLAN,'policies':policies.PLAN}


def register():
    p=dict(id=JOB,runner='benchmarks/v8_parallel_qualification/study.py',output='results/'+JOB,
           after=first.DEPENDENCY,studies={a:str(path.relative_to(ROOT)) for a,path in STUDIES.items()},
           hashes={},remoteHashes={},amendment='Parallel execution of all three unplayed cohorts on disjoint physical CPU lanes under a single source/compute lock. Round-robin allocation, at most 14 lanes in total, one shared startup permit. Each cohort retains its original source hashes, binary, pairings, clocks, gates, result directories and independent selection. Stop before scheduling if any constituent job or output already exists. No carryover of games between studies.')
    for path in STUDIES.values():
        spec=json.loads(path.read_bytes())
        if 'resources' in p and p['resources']!=spec['resources']:raise ValueError('resource budgets differ')
        p['resources']=spec['resources']
        for k in ('hashes','remoteHashes'):
            for name,h in spec[k].items():
                if p[k].setdefault(name,h)!=h:raise ValueError(name)
        p['hashes'][str(path.relative_to(ROOT))]=first.digest(path)
    for path in [Path(__file__).resolve(),Path(__file__).resolve().with_name('study.py')]:
        p['hashes'][str(path.relative_to(ROOT))]=first.digest(path)
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes())==p
    else:
        with TARGET.open('x') as f:json.dump(p,f,indent=2);f.write('\n')


if __name__=='__main__': register()
