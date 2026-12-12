"""Freeze the inventory-conditioned comparison before any real-data fitting."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.joint_belief.register_learning import source_closure
from benchmarks.inventory_learning.learning_data import read, sha


def main():
    identity = 'sketch5-inventory-learning-2026-11-13-v1'
    target = ROOT / 'benchmarks/plans' / (identity + '.json')
    assert not target.exists() and not (ROOT / 'results' / identity).exists()
    freeze = 'results/local-inventory-learning-data-freeze-2026-11-13-v1'
    inventory_path = freeze + '/inventory.json'
    inventory = read(ROOT / inventory_path)
    review = read(ROOT / freeze / 'review.json')
    assert review['passed'] and review['admitted'] and inventory['admitted']
    assert inventory['seed'] == 101170000 and inventory['counts']['train'] == 1204
    assert not inventory['outcomesUsed']
    assert min(inventory['postOpeningGroups'].values()) >= 50
    qualification = 'results/local-inventory-learning-qualification-2026-11-13-v1/review.json'
    pipeline = 'results/local-inventory-learning-pipeline-2026-11-13-v1/contracts.json'
    assert read(ROOT / qualification)['passed'] and read(ROOT / pipeline)['passed']
    assert not read(ROOT / pipeline)['heldOutResearchDataOpened']
    prior_plans = ['benchmarks/plans/local-inventory-learning-' + name + '-2026-11-13-v1.json'
                   for name in ('qualification', 'pipeline', 'data-freeze')]
    for path in prior_plans:
        for name, digest in read(ROOT / path)['hashes'].items():
            assert sha(ROOT / name) == digest, name
    initial = list(Path('benchmarks/inventory_learning').glob('*.py')) + [
        Path('scripts/remote_compute.py'), Path('scripts/remote_worker.py'),
        Path('scripts/remote_inventory_learning.py'), Path('scripts/remote_inventory_learning_status.py'),
        Path('scripts/learning/inventory_learning_worker.py'), Path('scripts/learning/process_tree.py')]
    sources = source_closure(initial)
    files = set(map(str, sources)) | set(prior_plans) | {
        inventory_path, freeze + '/review.json', freeze + '/collection-review.json',
        qualification, pipeline,
        'benchmarks/plans/inventory-conditioned-learning-design-2026-11-13-v1.json',
        'results/joint-belief-data-inventory-2026-11-13-v1.json',
        'results/sketch5-public-policy-model-2026-11-12-v1/environment.json'}
    files.update(row['path'] for row in inventory['games'])
    files.update('data/public-top20-2026-11-13-v3/' + name + '.json'
                 for name in ('plan', 'manifest', 'leaderboard', 'selection'))
    environment = read(ROOT / 'results/sketch5-public-policy-model-2026-11-12-v1/environment.json')
    plan = dict(id=identity, status='registered', createdAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/inventory_learning/study.py', python='.venv-attacker-v1/bin/python',
        resourceProfile='learning-rss-v1', wallSeconds=14400, output='results/' + identity,
        design='benchmarks/plans/inventory-conditioned-learning-design-2026-11-13-v1.json',
        collectionAmendment='Use audited V3 after V2 collection failed, preserving original training IDs, grouping, seeds, hyperparameters and gates.',
        hypothesis='Training within private-inventory constraints improves calibrated hidden-placement prediction relative to applying the same constraints only after training.',
        inventory=inventory_path, minimumEvaluationGroups=50, contractSeed=101180301,
        environmentReceipt='results/sketch5-public-policy-model-2026-11-12-v1/environment.json',
        fit=dict(seeds=[101170001, 101170002], arms=['raw_train', 'inventory_train'], epochs=8,
            learningRate=.0003, gradientCap=1, batchGames=4, workerWallSeconds=7200,
            initialization='Identical paired initialization and batch order; no warm start',
            selection='Lowest validation inventory-constrained post-opening NLL; earliest epoch on tie; seal all four before test'),
        evaluation=dict(samplingSeed=101170003, bootstrapSeed=101170004, bootstrapDraws=10000,
            minimumRelativeNllImprovement=.05, maximumCpuP95Seconds=.25,
            configurations='Both arms under inventory decoding, plus raw_train under raw decoding, for each seed',
            sampling='64 proposals at first/one-third/two-thirds/last post-opening private decision in each perspective',
            gate='Both seeds: >=5% lower test post-opening NLL than raw_train with the SAME inventory decoder; paired family95% gain lower>0; all/occupied Brier not worse than raw_train under EITHER decoder; all validity/latency checks pass',
            latency='32 longest prefixes, full-prefix encoding + private constraints +64samples +official observation and two inventory audits; three repetitions after warmup'),
        resources=dict(maximumWorkers=64, logicalCpusPerLane=4, reserveGiB=32, rssGateGiB=4,
            workerRssGiB=16, placementSampleSeconds=2, aggregateRssGiB=160, diskReserveGiB=12,
            fitting='Up to four idle GPUs with disjoint CPU lanes; otherwise four CPU fits',
            gpuMemoryGiBPerFit=12, parallelTimedGames=0),
        stoppingRule='Stop on integrity/infrastructure error. Preserve failed gates and all samples. No seed rerolls, epoch extensions or changed thresholds after test.',
        limitations=['Necessary inventory feasibility is not complete history compatibility',
            'Hidden enemy castling/en-passant rights are not reconstructed',
            'Public expert prediction is not on-policy strength or equilibrium evidence'],
        automaticGames=False, defaultChanged=False, arenaUpload=False,
        hashes={name: sha(ROOT / name) for name in sorted(files)},
        remoteHashes={'.venv-attacker-v1/bin/python': environment['pythonSha256']})
    with target.open('x') as f:
        json.dump(plan, f, indent=2)
        f.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)), sources=len(sources),
                         localPins=len(plan['hashes']), counts=inventory['counts'], groups=inventory['groups'])))


if __name__ == '__main__':
    main()
