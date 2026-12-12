"""Prepare, qualify, then freeze a new corpus; never changes an old manifest."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.action_value.register_learning_v2 import closure, read, sha
from benchmarks.paired_advantage.partition import query_key

IDENTITY = 'sketch5-paired-advantage-corpus-2026-11-12-v1'
DRAFT = ROOT / 'results/paired-advantage-draft-2026-11-12-v1.json'
CATALOG = ROOT / 'results/paired-advantage-prior-catalog-2026-11-12-v1.json'
CHECK = ROOT / 'results/local-paired-advantage-2026-11-12-v1'


def write(path, value):
    with path.open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def prepare():
    prior = ROOT / 'results/sketch5-action-value-learning-2026-11-12-v2'
    terminal = read(prior / 'terminal.json')
    assert not terminal['failed'] and terminal['provenancePassed'] and terminal['modelTrained']
    assert read(prior / 'prediction-review.json')['passed']
    assert not read(prior / 'evaluation.json')['passed']
    assert read(prior / 'data-review.json')['trainingAdmitted']
    reviews = [prior / f'parent-reviews/parent-{i:02d}.json' for i in range(768)]
    records = [read(p) for p in reviews]
    assert all(r['index'] == i and r['passed'] for i, r in enumerate(records))
    eligible = [r for r in records if r['eligible']]
    queries = []
    for split in ('validation', 'test'):
        rows = read(prior / f'data/{split}.json')
        queries.extend(query_key(r['features']) for r in rows)
    training = prior / 'data/train.json'
    assert sha(training) == '023a7c9065f018c0153a8580b91205e8b9cd5074438f539f2643b5bdb48fe374'
    provenance = reviews + [prior / f'data/{s}.json' for s in ('train', 'validation', 'test')]
    provenance += [prior / n for n in ('terminal.json', 'prediction-review.json', 'data-review.json')]
    write(CATALOG, dict(prefixes=[r['prefix'] for r in eligible],
                        consumedEvaluationQueries=sorted(set(queries)),
                        sourceHashes={str(p.relative_to(ROOT)): sha(p) for p in provenance},
                        oldFamilies=len({tuple(r['prefix']) for r in eligible}),
                        outcomeValuesExported=False, newCorpusOpened=False))
    old = read(ROOT / 'benchmarks/plans/sketch5-action-value-corpus-2026-11-12-v2.json')
    plan = deepcopy(old)
    targets = (24, 25, 32, 33, 40, 41, 48, 49, 56, 57, 64, 65)
    plan.update(id=IDENTITY, status='draft', runner='benchmarks/paired_advantage/study.py',
                protocol='docs/paired-advantage-design-2026-11-12.md', output='results/' + IDENTITY,
                priorCatalog=str(CATALOG.relative_to(ROOT)), trainingSource=str(training.relative_to(ROOT)),
                maximumParents=256, repeats=16, wallSeconds=21600,
                minimumGroups=dict(validation=96, test=96),
                cases=[dict(index=i, targetPly=targets[i % len(targets)],
                            seeds=[100110001 + 10 * i, 100110002 + 10 * i],
                            rolloutSeeds=[101210000 + 1000 * i + 10 * j for j in range(16)],
                            split='validation' if i < 128 else 'test') for i in range(256)],
                collectExcludedParents=True, automaticTraining=False, automaticStrengthGames=False)
    plan.pop('registeredAt', None)
    plan['learning'].update(arms=['absolute', 'paired'], seeds=[100390001, 100390002],
                            contractSeed=100380001, bootstrapSeed=100399001,
                            requiredGapMseRatio=.95, requiredGainOverAbsolute=.01,
                            selectionMetrics=dict(absolute='brierUpper', paired='gapMseUpper'))
    plan['learning'].pop('requiredBrierRatio', None)
    paths = set(old['hashes']) | {plan['protocol'], plan['priorCatalog'],
             'scripts/remote_paired_advantage.py', 'scripts/remote_paired_advantage_status.py',
             'scripts/learning/paired_advantage_worker.py'}
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT / 'benchmarks/paired_advantage').glob('*.py'))
    paths = closure(paths)
    plan['hashes'] = {p: sha(ROOT / p) for p in sorted(paths)}
    plan['remoteHashes'].update(read(CATALOG)['sourceHashes'])
    for p, h in plan['hashes'].items():
        if p in plan['remoteHashes']:
            assert plan['remoteHashes'].pop(p) == h, ('Changed frozen dependency', p)
    write(DRAFT, plan)
    print(json.dumps(dict(draft=str(DRAFT.relative_to(ROOT)), sourcePins=len(plan['hashes']),
                          remotePins=len(plan['remoteHashes']), registered=False)))


def register():
    plan = read(DRAFT)
    assert plan['status'] == 'draft' and plan['id'] == IDENTITY
    qualification = read(CHECK / 'result.json')
    assert qualification['passed'] and qualification['syntheticOnly']
    assert not qualification['realOutcomeFits'] and not qualification['newCorpusOpened']
    assert qualification['draftSha256'] == sha(DRAFT)
    assert qualification['inputHashesBefore'] == qualification['inputHashesAfter'] == plan['hashes']
    assert all(sha(ROOT / p) == h for p, h in plan['hashes'].items())
    plan['hashes'][str((CHECK / 'result.json').relative_to(ROOT))] = sha(CHECK / 'result.json')
    plan['hashes'][str(DRAFT.relative_to(ROOT))] = sha(DRAFT)
    plan.update(status='registered', registeredAt=datetime.now(timezone.utc).isoformat(),
                localQualification=str((CHECK / 'result.json').relative_to(ROOT)))
    destination = ROOT / 'benchmarks/plans' / (IDENTITY + '.json')
    write(destination, plan)
    print(json.dumps(dict(plan=str(destination.relative_to(ROOT)), sourcePins=len(plan['hashes']),
                          remotePins=len(plan['remoteHashes']), maximumContinuations=8192)))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--prepare', action='store_true')
    a = p.parse_args()
    prepare() if a.prepare else register()
