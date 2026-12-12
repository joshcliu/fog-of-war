"""Count recorded searches where the carry rule closes admission to fresh boards."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

from benchmarks.v7_alias_attack.local_check import ROOT, digest, write


def audit():
    source = ROOT / 'results/local-v7-same-seed-private-history-reproducibility-2026-11-27.json'
    archive = json.loads(source.read_bytes())
    sums = defaultdict(Counter)
    game_has_exposure = set()
    seats = 0
    for name, checksum in archive['pins'].items():
        path = ROOT / name
        if path.name not in ('white.jsonl.gz', 'black.jsonl.gz'):
            continue
        assert digest(path) == checksum
        seats += 1
        with gzip.open(path, 'rt') as stream:
            for line in stream:
                row = json.loads(line)
                if row.get('decisionSource') != 'search':
                    continue
                belief = row['positions']
                carried = row['carriedWorlds'] - row['offPathWorlds']
                fresh = row['freshWorlds']
                assert carried >= 0 and fresh >= 0 and row['rootWorlds'] == carried + fresh
                turn = row['seq']
                phase = 'turns1to8' if turn <= 8 else 'turns9to24' if turn <= 24 else 'turns25on'
                # Even if every on-history path is a different board, at least
                # one compatible state is absent from the on-history search.
                incomplete = belief > row['rootWorlds']
                closed = incomplete and carried >= 32 and fresh == 0
                if closed:
                    assert row['sampleCandidates'] == 0
                    game_has_exposure.add(str(path.parent.relative_to(ROOT)))
                for group in ('all', phase, path.name.split('.')[0]):
                    sums[group]['searches'] += 1
                    sums[group]['moreBoardsThanRootPaths'] += incomplete
                    sums[group]['closedByCarryWithUnrepresentedBoards'] += closed
                    sums[group]['closedWithAtLeast1024Compatible'] += closed and belief >= 1024
    assert seats == 1200
    return dict(sourceSha256=digest(source), auditSha256=digest(Path(__file__)), seats=seats,
                games=seats//2, affectedGames=len(game_has_exposure), groups=sums)


if __name__ == '__main__':
    write(ROOT/'results/local-v7-carried-search-exposure-2026-11-27.json', audit())
