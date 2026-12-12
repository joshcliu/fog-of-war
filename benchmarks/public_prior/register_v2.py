"""Register the compile-only repair with fresh, outcome-blind private cases."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parent_path = ROOT/'benchmarks/plans/sketch5-public-prior-foundation-2026-11-12-v1.json'
    plan = json.loads(parent_path.read_text())
    old_cases = plan['cases']
    inventory = json.loads((ROOT/'results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json').read_text())
    excluded = {g['group'] for g in inventory['games'] if g['teachers']}
    excluded.update(c['group'] for c in old_cases)
    candidates = sorted((g for g in inventory['games'] if g['group'] not in excluded),
                        key=lambda g: hashlib.sha256(('95220001:'+g['id']).encode()).hexdigest())
    cases = []
    for i, ply in enumerate([24,25,40,41,64,65,96,97]):
        game = next(g for g in candidates if g['group'] not in excluded and g['plies'] > ply)
        excluded.add(game['group'])
        cases.append(dict(id=game['id'], replay=game['path'], group=game['group'], sha256=game['sha256'],
                          ply=ply, side='white' if i % 2 == 0 else 'black', seed=95230001+i))
    identity = 'sketch5-public-prior-foundation-2026-11-12-v2'
    plan.update(id=identity, output='results/'+identity,
                registeredAt=datetime.now(timezone.utc).isoformat(),
                protocol='docs/public-prior-foundation-repair-2026-11-12-v2.md',
                build='.build/public-prior-linux-20261112-v2', contractSeed=95220002,
                caseSelectionSeed=95220001, cases=cases,
                repairOf=str(parent_path.relative_to(ROOT)),
                repair='Close missing Rust method delimiter; no algorithm, model, gate or budget change.')
    names = set(plan['hashes']) - {c['replay'] for c in old_cases}
    names.update(c['replay'] for c in cases)
    names.update(str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/public_prior').glob('*') if p.is_file())
    names.add(plan['protocol'])
    plan['hashes'] = {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in sorted(names)}
    target = ROOT/'benchmarks/plans'/(identity+'.json')
    with target.open('x') as out:
        json.dump(plan,out,indent=2);out.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)), cases=cases, sourcePins=len(plan['hashes'])),indent=2))


if __name__ == '__main__':
    main()
