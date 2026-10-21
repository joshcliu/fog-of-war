"""Compare identical expansion workloads with and without the fixed fog blend.

Run under benchmarks/compute_slot.py. Cold engine startup and JSON output are
included equally; repeated positions emphasize the cached-SF inference overhead.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import time


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--executable', type=Path, required=True)
    p.add_argument('--engine', type=Path, required=True)
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--positions', type=int, default=200)
    p.add_argument('--repeats', type=int, default=5)
    args = p.parse_args()
    if args.output.exists():
        raise ValueError('Refusing to overwrite runtime benchmark')
    data = json.loads(args.data.read_text())
    if any(row['split'] != 'train' for row in data['rows']):
        raise ValueError('Use training positions for runtime measurements')
    unique = sorted(set(r['childFen'] for r in data['rows']),
                    key=lambda x: hashlib.sha256(x.encode()).hexdigest())[:args.positions]
    request = '\n'.join(unique * args.repeats) + '\n'
    # Warm executable/engine pages before counterbalanced timed runs. Each
    # measured process still starts a fresh, identical Stockfish transaction.
    subprocess.run([str(args.executable.resolve()), '--probe', 'evaluate', '--engine', str(args.engine.resolve())],
                   input='\n'.join(unique) + '\n', text=True, capture_output=True, check=True, timeout=300)
    runs = []
    for mode in ('raw', 'fog', 'fog', 'raw'):
        command = [str(args.executable.resolve()), '--probe', 'evaluate', '--engine', str(args.engine.resolve())]
        if mode == 'fog':
            command += ['--fog-model', str(args.model.resolve()), '--fog-blend', '.15']
        start = time.perf_counter()
        result = subprocess.run(command, input=request, text=True, capture_output=True, check=True, timeout=300)
        elapsed = time.perf_counter() - start
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        if len(rows) != len(unique) * args.repeats:
            raise ValueError('Expansion count mismatch')
        runs.append({'mode': mode, 'seconds': elapsed, 'expansions': len(rows),
                     'childValues': sum(len(row['values']) for row in rows),
                     'stockfishCalls': rows[-1]['calls'], 'castleFallbacks': rows[-1]['castles']})
    if len(set(r['stockfishCalls'] for r in runs)) != 1 or len(set(r['childValues'] for r in runs)) != 1:
        raise ValueError('Unequal evaluator workloads')
    raw = statistics.median(r['seconds'] for r in runs if r['mode'] == 'raw')
    fog = statistics.median(r['seconds'] for r in runs if r['mode'] == 'fog')
    report = {'runs': runs, 'rawMedianSeconds': raw, 'fogMedianSeconds': fog,
              'relativeOverhead': fog / raw - 1.,
              'extraMicrosecondsPerChild': (fog-raw)*1e6/runs[0]['childValues'],
              'positions': len(unique), 'repeats': args.repeats,
              'unmeasuredWarmup': True,
              'dataSha256': hashlib.sha256(args.data.read_bytes()).hexdigest(),
              'modelSha256': hashlib.sha256(args.model.read_bytes()).hexdigest(),
              'executableSha256': hashlib.sha256(args.executable.read_bytes()).hexdigest(),
              'limits': 'Fixed expansion workload, with cached repeated SF calls. Does not measure full-agent wall-clock strength. Two runs per mode.'}
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
