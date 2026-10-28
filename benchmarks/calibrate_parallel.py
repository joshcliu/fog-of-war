"""Compare identical frozen-bot decisions alone and alongside another match.

The parent owns the shared compute slot throughout. The only intentional
concurrency is the two decision probes in each declared parallel block.
These measurements do not contribute to any playing-strength screen.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from referee import Bot, FowBoard, fow_moves, observation

CHAMPION = ROOT / 'results/arena-openings-v1'
MODEL_ROOT = ROOT / 'results/search-value-v2'
MODEL = MODEL_ROOT / 'reference/assets/fog-value-fit-v2.fog.model'
CONFIGS = {
    'champion256': (CHAMPION, 256, []),
    'roots64': (CHAMPION, 64, []),
    'roots128': (CHAMPION, 128, []),
    'fogValue15': (MODEL_ROOT, 256, ['--fog-model', str(MODEL), '--fog-blend', '.15']),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(name):
    board = FowBoard()
    white = name == 'white'
    views = [observation(board, white)]
    if not white:
        board.push_uci('e2e4')
        views.append(observation(board, white))
    return white, views, {move.uci() for move in fow_moves(board)}


def make_bot(config, name, seed, destination):
    root, worlds, extra = CONFIGS[config]
    side, views, legal = fixture(name)
    metrics = destination / 'metrics.jsonl'
    command = [str(root / 'reference/assets/obscuro'), '--mode', 'research',
               '--seconds', '1', '--worlds', str(worlds), '--capacity', '1000000',
               '--retained-worlds', '4096', '--seed', str(seed),
               '--metrics', str(metrics), *extra]
    bot = Bot(command, side, 180, 2)
    for ply, view in enumerate(views):
        bot.observe(view, ply)
    return bot, metrics, legal


def decide(prepared, barrier=None):
    bot, metrics, legal = prepared
    if barrier:
        barrier.wait(timeout=10)
    start = time.monotonic()
    try:
        move, latency = bot.move(180)
        rows = [json.loads(line) for line in metrics.read_text().splitlines()]
        if len(rows) != 1 or move not in legal:
            raise ValueError('Invalid move or metric count')
        return {'move': move, 'latency': latency, 'metrics': rows[0], 'failure': None,
                'startedMonotonic': start, 'finishedMonotonic': time.monotonic()}
    except Exception as error:
        return {'failure': repr(error), 'elapsed': time.monotonic() - start,
                'startedMonotonic': start, 'finishedMonotonic': time.monotonic()}


def condition(output, block, mode):
    prepared = []
    try:
        for role, cfg, name, seed in [
            ('target', block['config'], block['fixture'], block['seed']),
            ('buddy', 'champion256', 'black' if block['fixture'] == 'white' else 'white', block['seed'] + 10000),
        ]:
            path = output / block['id'] / mode / role
            path.mkdir(parents=True, exist_ok=False)
            prepared.append(make_bot(cfg, name, seed, path))
        start = time.monotonic()
        if mode == 'parallel':
            barrier = threading.Barrier(2)
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(decide, p, barrier) for p in prepared]
                records = [f.result() for f in futures]
        else:
            records = [decide(p) for p in prepared]
        return {'target': records[0], 'buddy': records[1], 'elapsed': time.monotonic() - start}
    except Exception as error:
        return {'conditionFailure': repr(error)}
    finally:
        for bot, _, _ in prepared:
            bot.close()


def quantile(values, q):
    values = sorted(values)
    at = (len(values) - 1) * q
    lo, hi = math.floor(at), math.ceil(at)
    return values[lo] * (hi - at) + values[hi] * (at - lo) if lo != hi else values[lo]


def report(blocks):
    ratios, buddy, iterations, errors = {}, [], {}, []
    latencies = {'isolated': [], 'parallel': []}
    speedups = []
    for block in blocks:
        if any('conditionFailure' in block[m] for m in latencies):
            errors.append({'id': block['id'], 'reason': 'condition failure'})
            continue
        valid = True
        for mode in latencies:
            for role in ('target', 'buddy'):
                r = block[mode][role]
                if r.get('failure') or r.get('metrics', {}).get('fallback'):
                    errors.append({'id': block['id'], 'mode': mode, 'role': role,
                                   'failure': r.get('failure'), 'fallback': r.get('metrics', {}).get('fallback')})
                    valid = False
                else:
                    latencies[mode].append(r['latency'])
        if not valid:
            continue
        a, b = block['isolated'], block['parallel']
        for key, target in [('expansions', ratios), ('iterations', iterations)]:
            denom, numer = a['target']['metrics'].get(key, 0), b['target']['metrics'].get(key, 0)
            if not denom or not numer:
                errors.append({'id': block['id'], 'reason': 'missing search work', 'metric': key})
                continue
            target.setdefault(block['config'], []).append(numer / denom)
        buddy.append(b['buddy']['metrics']['expansions'] / a['buddy']['metrics']['expansions'])
        speedups.append(a['elapsed'] / b['elapsed'])
    gm = lambda values: math.exp(statistics.mean(map(math.log, values)))
    means = {k: gm(v) for k, v in ratios.items()}
    all_ratios = [v for group in ratios.values() for v in group]
    rng = random.Random(7980)
    boot = [gm(rng.choices(all_ratios, k=len(all_ratios))) for _ in range(10000)] if all_ratios else []
    interval = [quantile(boot, .025), quantile(boot, .975)] if boot else None
    latency_ratio = quantile(latencies['parallel'], .95) / quantile(latencies['isolated'], .95) if all(latencies.values()) else None
    gate = (len(blocks) == 48 and not errors and len(means) == 4
            and min(means.values()) >= .90 and interval[0] >= .90
            and max(means.values()) - min(means.values()) <= .10 and latency_ratio <= 1.10)
    return {'blocks': len(blocks), 'targetExpansionRatiosGeometricMean': means,
            'targetIterationRatiosGeometricMean': {k: gm(v) for k, v in iterations.items()},
            'pooledExpansionRatio': gm(all_ratios) if all_ratios else None,
            'pooledExpansionBootstrap95': interval,
            'buddyExpansionRatio': gm(buddy) if buddy else None,
            'p95LatencySeconds': {k: quantile(v, .95) if v else None for k, v in latencies.items()},
            'p95LatencyRatio': latency_ratio,
            'medianTwoDecisionSpeedup': statistics.median(speedups) if speedups else None,
            'errors': errors, 'fullGameSmokeEligible': gate,
            'scope': 'Identical opening observations only. Full games may incur different memory, belief and tree costs; no strength conclusion.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if (args.output / 'blocks.jsonl').exists():
        raise ValueError('Existing calibration; do not rerun or overwrite')
    sources = [Path(__file__), ROOT / 'vendor/mit-starter/referee.py', MODEL]
    for root in (CHAMPION, MODEL_ROOT):
        sources.extend([root / 'reference/assets/obscuro', root / 'reference/assets/stockfish14'])
    hashes = {str(path): sha(path) for path in sources}
    (args.output / 'provenance.json').write_text(json.dumps({
        'startedAt': datetime.now(timezone.utc).isoformat(), 'hashes': hashes,
        'python': sys.version, 'planSha256': sha(args.output / 'plan.json'),
    }, indent=2) + '\n')
    specs = []
    for repeat in range(6):
        configs = list(CONFIGS)
        random.Random(7980 + repeat).shuffle(configs)
        for config in configs:
            for name in ('white', 'black'):
                specs.append({'id': f'{repeat}-{config}-{name}', 'config': config,
                              'fixture': name, 'seed': 53000 + len(specs),
                              'order': ['isolated', 'parallel'] if repeat % 2 == 0 else ['parallel', 'isolated']})
    blocks = []
    with compute_slot('controlled two-match concurrency calibration'):
        for spec in specs:
            block = dict(spec)
            for mode in spec['order']:
                block[mode] = condition(args.output, spec, mode)
            blocks.append(block)
            with (args.output / 'blocks.jsonl').open('a') as f:
                f.write(json.dumps(block) + '\n')
            print(f'Completed calibration block {len(blocks)}/{len(specs)}: {spec["id"]}', flush=True)
        if any(sha(Path(path)) != digest for path, digest in hashes.items()):
            raise ValueError('Provenance changed during calibration')
        result = report(blocks)
        (args.output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2), flush=True)


if __name__ == '__main__':
    main()
