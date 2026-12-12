"""Freeze every eligible decision using private override telemetry, then attach its prefix."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile


def make_cases(metrics, archives):
    selected = {}
    for line in gzip.decompress(metrics.read_bytes()).splitlines():
        key, _, rows = json.loads(line)
        if key.startswith('attack-confirm-'):
            selected[key] = [row for row in rows if row['kingRiskBestWhole'] > row['kingRiskWhole'] + 1e-10]
    repo = Path(__file__).resolve().parents[4]
    cases = []
    for archive in archives:
        with tarfile.open(archive) as container:
            for member in container:
                if not member.isfile() or not member.name.endswith('.json.gz'):
                    continue
                parts = Path(member.name).parts
                group = parts[0] if len(parts) > 1 else 'attack-confirm-v10'
                slot = parts[-1].split('.')[0]
                rows = selected.get(group + '/' + slot, [])
                if not rows:
                    continue
                data = container.extractfile(member).read()
                replay = json.loads(gzip.decompress(data))
                other = group.rsplit('-', 1)[-1]
                plan_path = repo / 'benchmarks/arena_route/release' / f'plan_attack_credit_confirm_{other}.json'
                plan = json.loads(plan_path.read_text())
                arm, pair, color = slot.split('-')
                assert arm == 'A3'
                for row in rows:
                    ply = 2 * (row['seq'] - 1) + int(color == 'black')
                    frames = replay['frames'][:ply + 2]
                    assert len(frames) == ply + 2 and frames[-1]['move'] == row['move']
                    cases.append(dict(id=f'{other}-{slot}-{ply}', pair=int(pair), color=color, ply=ply,
                                      opponent=Path(plan['opponentPackage']).name, seed=plan['firstSeed'] + int(pair),
                                      riskBefore=row['kingRiskWhole'], riskAfter=row['kingRiskBestWhole'],
                                      search=row['kingSearchedMove'], played=row['move'], frames=frames,
                                      source=member.name, digest=hashlib.sha256(data).hexdigest()))
    if len(cases) != 20 or len({case['id'] for case in cases}) != len(cases):
        raise ValueError('Incomplete or duplicate historical cases')
    return sorted(cases, key=lambda c: c['id'])


if __name__ == '__main__':
    cases = make_cases(Path(sys.argv[1]), list(map(Path, sys.argv[2:])))
    sys.stdout.buffer.write(gzip.compress(json.dumps(cases, separators=(',', ':')).encode(), mtime=0))
