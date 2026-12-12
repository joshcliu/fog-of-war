"""Preserve V1 setup failure and register its startup repair with fresh families."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()


def main():
    parent='benchmarks/plans/sketch5-readout-response-2026-11-12-v1.json'
    plan=read(parent);assert read(plan['output']+'/terminal.json')['failed']
    assert read(plan['output']+'/contracts/result.json')['passed']
    assert not list((ROOT/plan['output']).glob('*/observed-turn.json'))
    assert all(sha(p)==h for p,h in plan['hashes'].items())
    inventory=read('results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json')
    excluded={g['group'] for g in inventory['games'] if g['teachers']}
    for p in (ROOT/'benchmarks/plans').glob('*.json'):
        if p.name.startswith(('sketch5-public-prior-foundation-2026-11-12',
                              'sketch5-guard-monotonic-games-2026-11-12',
                              'sketch5-readout-response-2026-11-12')):
            excluded.update(c['group'] for c in json.loads(p.read_text()).get('cases',[]))
    ordered=sorted(inventory['games'],key=lambda g:hashlib.sha256(('95920000:'+g['id']).encode()).hexdigest())
    cases=[]
    for i,ply in enumerate((24,25,40,41,60,61,80,81)):
        g=next(g for g in ordered if g['group'] not in excluded and g['plies']>ply);excluded.add(g['group'])
        cases.append(dict(id=g['id'],replay=g['path'],sha256=g['sha256'],group=g['group'],ply=ply,
            side='white' if ply%2==0 else 'black',seed=95920001+i))
    identity='sketch5-readout-response-2026-11-12-v2'
    plan.update(id=identity,output='results/'+identity,registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/readout_response/study_v2.py',protocol='docs/readout-response-repair-2026-11-12-v2.md',
        seed=95920000,cases=cases,repairOf=parent)
    paths=set(plan['hashes'])|{parent,plan['protocol'],'benchmarks/readout_response/register_v2.py',
        plan['runner'],'scripts/learning/readout_worker_v2.py','scripts/remote_readout_v2.py',
        'scripts/remote_readout_status_v2.py'}
    paths.update(c['replay'] for c in cases)
    plan['hashes']={p:sha(p) for p in sorted(paths)}
    target=ROOT/'benchmarks/plans'/(identity+'.json')
    with target.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)),pins=len(paths),cases=cases),indent=2))


if __name__=='__main__':main()
