"""Time the isolated C++ predictor on training states; run under compute_slot."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--probe', type=Path, required=True)
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        raise ValueError('Refusing to overwrite microbenchmark')
    data = json.loads(args.data.read_text())
    if any(row['split'] != 'train' for row in data['rows']):
        raise ValueError('Use only training states for runtime measurements')
    by_fen = {row['childFen']: row for row in data['rows']}
    fens = sorted(by_fen, key=lambda x: hashlib.sha256(x.encode()).hexdigest())[:200]
    request = ''.join(f'{fen}\t{by_fen[fen]["sf"]:.17g}\n' for fen in fens)
    result = subprocess.run([str(args.probe.resolve()), str(args.model.resolve())],
                            input=request, text=True, capture_output=True, check=True, timeout=60)
    report = json.loads(result.stdout)
    for name in ('probe', 'data', 'model'):
        report[name + 'Sha256'] = hashlib.sha256(getattr(args, name).read_bytes()).hexdigest()
    report['limits'] = 'Direct hot-cache prediction call cost on200training states, excluding SF, search, and protocol overhead.'
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
