"""Register a diagnostic-method repair with unchanged actors and fresh contexts."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()


def main():
    parent='benchmarks/plans/sketch5-guard-monotonic-games-2026-11-12-v1.json'
    plan=read(parent)
    assert read(plan['output']+'/terminal.json')['failed']
    assert not list((ROOT/plan['output']).glob('*/game/replay.json'))
    for name in ('benchmarks/guard_monotonic/patch.py','benchmarks/guard_monotonic_games/controller.py',
                 'benchmarks/guard_monotonic_games/wire.py','benchmarks/guard_monotonic_games/match.py',
                 'benchmarks/guard_monotonic_games/audit.py'):
        assert sha(name)==plan['hashes'][name]
    inventory=read('results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json')
    excluded={g['group']for g in inventory['games']if g['teachers']}
    excluded.update(c['group']for c in plan['cases'])
    for version in (1,2):
        excluded.update(c['group']for c in read(f'benchmarks/plans/sketch5-public-prior-foundation-2026-11-12-v{version}.json')['cases'])
    ordered=sorted(inventory['games'],key=lambda g:hashlib.sha256(('95720000:'+g['id']).encode()).hexdigest())
    cases=[]
    for i,ply in enumerate((24,25,40,41)):
        g=next(g for g in ordered if g['group']not in excluded and g['plies']>ply);excluded.add(g['group'])
        cases.append(dict(id=g['id'],replay=g['path'],sha256=g['sha256'],group=g['group'],ply=ply,
            side='white'if ply%2==0 else'black',seed=95720001+i))
    identity='sketch5-guard-monotonic-games-2026-11-12-v2'
    plan.update(id=identity,output='results/'+identity,registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/guard_monotonic_games/study_v2.py',cases=cases,qualificationSeed=95720000,
        protocol='docs/guard-monotonic-games-repair-2026-11-12-v2.md',repairOf=parent,
        repair='Fixed-work raw-search parity bypasses optional material guards in all arms; timed production guards remain unchanged.')
    for stage in ('safety','screen'):
        for spec in plan[stage]:
            spec['seed']+=100000;spec['id']=f"{stage}-{spec['seed']}-"+('white'if spec['white']else'black')
    names=set(plan['hashes'])|{plan['protocol'],parent,'benchmarks/guard_monotonic_games/register_v2.py',
        'benchmarks/guard_monotonic_games/qualify_v2.py','benchmarks/guard_monotonic_games/study_v2.py',
        'scripts/learning/guard_games_worker_v2.py','scripts/remote_guard_games_v2.py','scripts/remote_guard_games_status_v2.py'}
    names.update(c['replay']for c in cases)
    plan['hashes']={p:sha(p)for p in sorted(names)}
    path=ROOT/'benchmarks/plans'/(identity+'.json')
    with path.open('x')as stream:json.dump(plan,stream,indent=2);stream.write('\n')
    print(json.dumps(dict(plan=str(path.relative_to(ROOT)),pins=len(names),cases=cases),indent=2))


if __name__=='__main__':main()
