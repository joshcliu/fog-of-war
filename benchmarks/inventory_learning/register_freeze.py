"""Register the closed V3 collection audit and outcome-blind family split."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.joint_belief.register_learning import source_closure
from benchmarks.inventory_learning.learning_data import read, sha


def main():
    identity = 'local-inventory-learning-data-freeze-2026-11-13-v1'
    target = ROOT / 'benchmarks/plans' / (identity + '.json')
    collection = Path('data/public-top20-2026-11-13-v3')
    old_path = 'results/joint-belief-data-inventory-2026-11-13-v1.json'
    assert not target.exists() and not (ROOT / 'results' / identity).exists()
    assert read(ROOT / collection / 'progress.json')['status'] == 'completed'
    sources = source_closure([Path('benchmarks/inventory_learning/freeze.py'),
                              Path('benchmarks/inventory_learning/register_freeze.py'),
                              Path('benchmarks/public_policy/collect_v2.py')])
    files = set(map(str, sources)) | {old_path,
        'benchmarks/plans/inventory-conditioned-learning-design-2026-11-13-v1.json'}
    files.update(str(p.relative_to(ROOT)) for p in (ROOT / collection).rglob('*')
                 if p.is_file() and p.suffix in ('.json', '.jsonl'))
    files.update(r['path'] for r in read(ROOT / old_path)['games'])
    manifest = read(ROOT / collection / 'manifest.json')
    files.update(r['source'] for r in manifest['games']
                 if not r['source'].startswith('https://'))
    plan = dict(id=identity, createdAt=datetime.now(timezone.utc).isoformat(),
        status='registered', runner='benchmarks/inventory_learning/freeze.py',
        output='results/' + identity, collection=str(collection), oldInventory=old_path,
        splitSeed=101170000, minimumPostOpeningGroups=50,
        purpose='Verify closed collection eligibility/cadence/cache identity, then freeze new families against all previously used games.',
        collectionAmendment='The design named failed V2; use independently collected V3, with unchanged split seed, family rule, training IDs and gates.',
        selection='Hash parity over complete unseen families; no results or predictions used.',
        stoppingRule='Preserve audit failures; fewer than 50 post-opening groups in either split prohibits fits. No recollection or split tuning from this script.',
        resources=dict(local=True, threads=1, wallSeconds=600, computeSlot=True),
        trainingLaunched=False, defaultChanged=False, arenaUpload=False,
        hashes={p: sha(ROOT / p) for p in sorted(files)})
    with target.open('x') as f:
        json.dump(plan, f, indent=2)
        f.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)), pins=len(plan['hashes']))))


if __name__ == '__main__':
    main()
