"""Fixed-checkpoint CPU timing from permitted current private inputs.

No fitting, test-set accuracy measurement, search, or playing-bot integration.
Loading history and weights is separate; each timed call includes encoding,
packing, CPU inference, conversion and probability validation.
"""
import hashlib
import math
from pathlib import Path
import random
import time

import chess
import numpy as np
import torch

from benchmarks.private_move_prior.inventory import read, sha
from research.move_prior.private import Stream, batch, encode
from research.move_prior.model import MovePrior


def validate(probabilities, mask):
    if probabilities.shape != mask.shape or mask.dtype != np.bool_:
        raise ValueError('Probability/mask mismatch')
    if not mask.any(axis=1).all() or not np.isfinite(probabilities).all():
        raise ValueError('Invalid probability row')
    if (np.abs(probabilities.sum(axis=1) - 1) > 2e-6).any():
        raise ValueError('Distribution is not normalized')
    if (probabilities[~mask] != 0).any():
        raise ValueError('Illegal action received mass')
    floor = .2 / mask.sum(axis=1, keepdims=True)
    if ((probabilities + 1e-7 < floor) & mask).any():
        raise ValueError('Uniform support floor violated')


def fixtures(root, spec):
    """Validation-only private histories; no referee board is opened."""
    root = Path(root); gate = read(root / 'gate.json')
    assert gate['passed'] and sha(root / 'export/dataset.json') == gate['datasetSha256']
    manifest = read(root / 'export/dataset.json'); rows = []; opened = []
    for game in manifest['records']:
        if game['split'] != 'validation':
            continue
        folder = root / 'export' / game['directory']; record = read(folder / 'record.json')
        assert sha(folder / 'record.json') == game['recordSha256']
        for role in record['roles']:
            path = folder / (role['side'] + '-private.json')
            assert sha(path) == role['privateSha256']; opened.append(str(path))
            side = role['side'] == 'white'; stream = Stream(side)
            for event in read(path):
                assert event['ply'] == stream.ply
                view = stream.observe(event['observation'])
                if view is not None:
                    rows.append(dict(game=game['id'], ply=event['ply'], side=side,
                        observation=event['observation'], rights=stream.tracker.rights,
                        legal=list(view.moves), privateFen=view.private_fen))
                    stream.record(event['ownMove'])
    assert len(rows) == 1862 and len(opened) == 40
    indexes = list(range(len(rows))); random.Random(spec['seed']).shuffle(indexes)
    count = spec['batchSize'] * spec['distinctBatches']
    assert count <= len(rows)
    return [[rows[j] for j in indexes[i:i + spec['batchSize']]]
            for i in range(0, count, spec['batchSize'])], opened


def predict(model, rows):
    views = [encode(r['observation'], r['side'], r['rights'],
                    [chess.Move.from_uci(m) for m in r['legal']], r['privateFen']) for r in rows]
    features, actions, mask = batch(views)
    probabilities = model(torch.from_numpy(features), torch.from_numpy(actions),
                          torch.from_numpy(mask)).numpy().astype(np.float64)
    validate(probabilities, mask)
    return probabilities, mask


def run(root, plan, output):
    from benchmarks.sketch5_parallel import save
    root, output = Path(root), Path(output)
    freeze = plan['latency']; torch.set_num_threads(1); torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    assert not torch.cuda.is_initialized() and torch.get_num_threads() == 1
    batches, opened = fixtures(root / plan['qualifiedData'], freeze)
    save(output / 'fixtures.json', dict(batches=batches, openedFiles=opened, split='validation'))
    results = []; seeds = []
    with torch.inference_mode():
        for selection in plan['models']:
            checkpoint_path = root / selection['checkpoint']
            assert sha(checkpoint_path) == selection['sha256']
            start = time.perf_counter()
            checkpoint = torch.load(checkpoint_path, map_location='cpu', weights_only=True)
            assert checkpoint['seed'] == selection['seed'] and checkpoint['epoch'] == selection['epoch']
            assert checkpoint['datasetSha256'] == plan['datasetSha256']
            model = MovePrior().cpu().eval(); model.load_state_dict(checkpoint['state'], strict=True)
            load_seconds = time.perf_counter() - start
            for rows in batches:  # Exactly four warmup calls per seed; all retained separately.
                predict(model, rows)
            for index in range(freeze['measuredBatchesPerSeed']):
                rows = batches[index % len(batches)]
                wall = time.perf_counter_ns(); cpu = time.process_time_ns()
                probabilities, mask = predict(model, rows)
                elapsed = (time.perf_counter_ns() - wall) / 1e9
                cpu_elapsed = (time.process_time_ns() - cpu) / 1e9
                path = output / f"{selection['seed']}-{index:03d}.npz"
                np.savez_compressed(path, probabilities=probabilities, mask=mask)
                row = dict(seed=selection['seed'], index=index, fixture=index % len(batches),
                    batchSize=len(rows), elapsedSeconds=elapsed, cpuSeconds=cpu_elapsed,
                    file=path.name, sha256=sha(path))
                results.append(row)
                save(output / 'progress.json', dict(completedBatches=len(results), expectedBatches=80))
            seeds.append(dict(seed=selection['seed'], checkpointSha256=selection['sha256'],
                loadSeconds=load_seconds, warmupCalls=len(batches)))
    save(output / 'measurements.json', dict(seeds=seeds, batches=results,
        fixtureSha256=sha(output / 'fixtures.json'), sourceSha256=sha(__file__),
        gpuUsed=False, torchThreads=torch.get_num_threads(), fitting=False,
        timedScope='private encoding + packing + CPU inference + conversion + validation',
        excludedScope='history loading, model startup, observation/legal generation, disk archival'))


def summarize(rows, seeds, count, limit):
    expected = [(s, i) for s in seeds for i in range(count)]
    assert [(r['seed'], r['index']) for r in rows] == expected
    summaries = []
    for seed in seeds:
        values = [r['elapsedSeconds'] for r in rows if r['seed'] == seed]
        assert all(math.isfinite(x) and x > 0 for x in values)
        ordered = sorted(values); p95 = ordered[math.ceil(.95 * count) - 1]
        summaries.append(dict(seed=seed, samples=count, p95Seconds=p95,
            medianSeconds=(ordered[(count - 1)//2] + ordered[count//2])/2,
            maximumSeconds=max(values), passed=p95 <= limit))
    return dict(passed=all(r['passed'] for r in summaries), seeds=summaries)


def review(plan, folder):
    folder = Path(folder); evidence = read(folder / 'measurements.json')
    assert not evidence['fitting'] and not evidence['gpuUsed'] and evidence['torchThreads'] == 1
    assert sha(folder / 'fixtures.json') == evidence['fixtureSha256']
    fixtures_saved = read(folder / 'fixtures.json')
    assert fixtures_saved['split'] == 'validation'
    assert len(fixtures_saved['batches']) == plan['latency']['distinctBatches']
    assert [r['checkpointSha256'] for r in evidence['seeds']] == [s['sha256'] for s in plan['models']]
    assert all(r['warmupCalls'] == 4 for r in evidence['seeds'])
    for row in evidence['batches']:
        assert row['batchSize'] == plan['latency']['batchSize'] == 256
        assert row['fixture'] == row['index'] % 4
        path = folder / row['file']; assert sha(path) == row['sha256']
        with np.load(path, allow_pickle=False) as z:
            p, mask = z['probabilities'], z['mask']
        validate(p, mask)
        assert len(p) == 256 and len(mask) == 256
        assert list(mask.sum(axis=1)) == [len(r['legal']) for r in fixtures_saved['batches'][row['fixture']]]
    score = summarize(evidence['batches'], [s['seed'] for s in plan['models']],
                      plan['latency']['measuredBatchesPerSeed'], plan['latency']['p95LimitSeconds'])
    return dict(score, distributionsReviewed=len(evidence['batches'])*256,
        measurementsSha256=sha(folder / 'measurements.json'), strengthEvidence=False)


def contracts():
    cases = []
    rows = [dict(seed=s, index=i, elapsedSeconds=.01) for s in (1, 2) for i in range(40)]
    assert summarize(rows, [1, 2], 40, .05)['passed']
    slow = [dict(r, elapsedSeconds=.06) if r['seed'] == 2 else r for r in rows]
    assert not summarize(slow, [1, 2], 40, .05)['passed']
    for bad in (rows[:-1], rows[::-1], [dict(r, elapsedSeconds=float('nan')) for r in rows]):
        try:
            summarize(bad, [1, 2], 40, .05)
        except AssertionError:
            cases.append('invalid timing evidence rejected')
        else:
            raise AssertionError('Invalid timing evidence accepted')
    mask = np.asarray([[True, True, False]])
    validate(np.asarray([[.5, .5, 0.]]), mask)
    for p in ([[.5, .5, .1]], [[.01, .99, 0]], [[float('nan'), .5, 0]]):
        try:
            validate(np.asarray(p), mask)
        except ValueError:
            cases.append('invalid distribution rejected')
        else:
            raise AssertionError('Invalid distribution accepted')
    return dict(passed=True, rejectionControls=len(cases), slowSecondSeedRejected=True)
