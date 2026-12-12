"""Freeze one executable study before real-data fitting; no compute or dispatch."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads((ROOT / path).read_text())


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def source_closure(initial):
    pending = list(initial)
    seen = set()
    while pending:
        path = Path(pending.pop())
        if path in seen:
            continue
        seen.add(path)
        tree = ast.parse((ROOT / path).read_text(), filename=str(path))
        modules = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.extend((alias.name, 0) for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.append((node.module or '', node.level))
                modules.extend(('.'.join(filter(None, (node.module, alias.name))), node.level)
                               for alias in node.names if alias.name != '*')
        for name, level in modules:
            bases = [path.parent] if level else [Path(), path.parent, Path('vendor/mit-starter')]
            if level:
                for _ in range(level - 1):
                    bases = [p.parent for p in bases]
            for base in bases:
                location = base.joinpath(*name.split('.'))
                for candidate in (location.with_suffix('.py'), location / '__init__.py'):
                    if (ROOT / candidate).is_file() and candidate not in seen:
                        pending.append(candidate)
        for directory in path.parents:
            init = directory / '__init__.py'
            if (ROOT / init).is_file() and init not in seen:
                pending.append(init)
    return seen


def main():
    identity = 'sketch5-joint-belief-learning-2026-11-13-v1'
    target = ROOT / 'benchmarks/plans' / (identity + '.json')
    assert not target.exists() and not (ROOT / 'results' / identity).exists()
    inventory_path = 'results/joint-belief-data-inventory-2026-11-13-v1.json'
    inventory = read(inventory_path)
    assert inventory['groups']['validation'] >= 50 and inventory['groups']['test'] >= 50
    assert inventory['seed'] == 101140000 and not inventory['outcomesUsed']
    plans = ['benchmarks/plans/local-joint-belief-' + name + '-2026-11-13-v1.json'
             for name in ('foundation', 'export', 'grouping', 'learning-contracts', 'evaluation-contracts')]
    for name in ('learning-contracts', 'evaluation-contracts'):
        assert read(f'results/local-joint-belief-{name}-2026-11-13-v1/review.json')['passed']
    for path in plans:
        prior = read(path)
        for name, expected in prior.get('hashes', {}).items():
            assert sha(name) == expected, name
    starts = list(Path('benchmarks/joint_belief').glob('*.py')) + [
        Path('research/selfplay/joint_belief.py'),
        Path('scripts/remote_compute.py'), Path('scripts/remote_worker.py'),
        Path('scripts/remote_joint_belief_learning.py'), Path('scripts/remote_joint_belief_status.py'),
        Path('scripts/learning/joint_belief_learning_worker.py'), Path('scripts/learning/process_tree.py')]
    sources = source_closure(starts)
    names = set(map(str, sources)) | set(plans) | {
        inventory_path, 'results/joint-belief-foundation-receipt-2026-11-13-v1.json',
        'results/public-top20-collection-review-2026-11-13-v1.json',
        'results/local-joint-belief-learning-contracts-2026-11-13-v1/review.json',
        'results/local-joint-belief-evaluation-contracts-2026-11-13-v1/review.json',
        'benchmarks/plans/joint-belief-data-and-learning-design-2026-11-13-v1.json',
        'results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json',
        'results/sketch5-public-policy-model-2026-11-12-v1/environment.json'}
    # Preserve the entire grouping universe, including excluded families, while
    # the fit loader can open only training/validation exported streams.
    names.update(row['path'] for row in inventory['games'])
    for day in ('12', '13'):
        names.update(f'data/public-top20-2026-11-{day}-v1/{name}.json'
                     for name in ('plan', 'manifest', 'leaderboard', 'selection'))
    environment = read('results/sketch5-public-policy-model-2026-11-12-v1/environment.json')
    plan = dict(id=identity, status='registered', createdAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/joint_belief/study.py', python='.venv-attacker-v1/bin/python',
        resourceProfile='learning-rss-v1', wallSeconds=14400, output='results/' + identity,
        design='benchmarks/plans/joint-belief-data-and-learning-design-2026-11-13-v1.json',
        hypothesis='Joint hidden-placement conditioning improves private-history prediction over matched prefix-independent inventory control.',
        inventory=inventory_path, minimumEvaluationGroups=50, contractSeed=101130401,
        environmentReceipt='results/sketch5-public-policy-model-2026-11-12-v1/environment.json',
        fit=dict(seeds=[101140001, 101140002], arms=['inventory_control', 'joint'], epochs=8,
                 learningRate=.0003, gradientCap=1, batchGames=4, workerWallSeconds=7200,
                 selection='Lowest validation post-opening NLL; earliest epoch on tie; all four selected before test'),
        evaluation=dict(samplingSeed=101140004, bootstrapSeed=101140003, bootstrapDraws=10000,
            minimumRelativeNllImprovement=.05, maximumCpuP95Seconds=.25,
            sampling='64 proposals at first/one-third/two-thirds/last post-opening private decision in each perspective',
            gate='Both seeds: >=5% lower test post-opening NLL, paired family95% gain lower>0, all/occupied sampled Brier not worse, all validity checks, CPU p95<=.25s',
            latency='32 longest prefixes, full-prefix encoding + constraints +64samples +official observation audit; three repetitions after warmup'),
        resources=dict(maximumWorkers=64, logicalCpusPerLane=4, reserveGiB=32, rssGateGiB=4,
            workerRssGiB=16, placementSampleSeconds=2, aggregateRssGiB=160, diskReserveGiB=12,
            fitting='Up to four idle GPUs with disjoint CPU lanes; otherwise up to four CPU workers',
            gpuMemoryGiBPerFit=12, parallelTimedGames=0),
        stoppingRule='Stop on integrity/infrastructure error. Preserve every failure and all samples; no seed rerolls or post-outcome parameter changes.',
        limitations=['Placements are current-observation/inventory consistent, not full-history certificates',
            'Hidden enemy castling/EP histories are not reconstructed',
            'Control shares inventory constraints; prefix conditioning includes visible tokens',
            'Public expert mixture is not an on-policy self-play distribution'],
        automaticGames=False, defaultChanged=False, arenaUpload=False,
        hashes={name: sha(name) for name in sorted(names)},
        remoteHashes={'.venv-attacker-v1/bin/python': environment['pythonSha256']})
    with target.open('x') as f:
        json.dump(plan, f, indent=2)
        f.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)), sourceFiles=len(sources),
                         localPins=len(plan['hashes']), remotePins=len(plan['remoteHashes']),
                         games=inventory['counts'], groups=inventory['groups'])))


if __name__ == '__main__':
    main()
