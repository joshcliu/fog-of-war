"""Register only the audited clock-serialization repair and fresh game seeds."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()


def main():
    parent='benchmarks/plans/sketch5-public-prior-games-2026-11-12-v1.json'
    plan=json.loads((ROOT/parent).read_text())
    audit='results/public-prior-games-safety-reaudit-2026-11-12-v1.json'
    assert json.loads((ROOT/audit).read_text())['allPassed']
    for path in ('benchmarks/public_prior_games/controller.py','benchmarks/public_prior_games/wire.py',
                 'benchmarks/public_prior/inference.py','benchmarks/public_prior_games/match.py'):
        assert sha(path)==plan['hashes'][path], 'Unexpected actor change'
    identity='sketch5-public-prior-games-2026-11-12-v2'
    plan.update(id=identity,output='results/'+identity,registeredAt=datetime.now(timezone.utc).isoformat(),
                protocol='docs/public-prior-games-repair-2026-11-12-v2.md',repairOf=parent,
                repair='Private-feature audit uses independently bounded wire clock instead of rounded replay clock; actors unchanged.')
    for stage in ('safety','screen'):
        for spec in plan[stage]:
            spec['seed']+=100000
            spec['id']=f"{stage}-{spec['seed']}-"+('white' if spec['white'] else 'black')
    names=set(plan['hashes'])|{plan['protocol'],audit,'benchmarks/public_prior_games/register_v2.py',
                             'scripts/remote_prior_games_status_v2.py'}
    plan['hashes']={p:sha(p) for p in sorted(names)}
    target=ROOT/'benchmarks/plans'/(identity+'.json')
    with target.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)),pins=len(names),safety=len(plan['safety']),screen=len(plan['screen'])),indent=2))


if __name__=='__main__':main()
