"""Read the submitted sampler's completion telemetry in the audited v7 self-play archive."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

from benchmarks.v7_target_structure import twin_histories as archive
from benchmarks.v7_target_structure.terminal_defenses import OUT as ENDINGS


ROOT = archive.ROOT
OUT = ROOT / 'results/local-v7-placement-prior-activity-2026-11-27.json'


def mode(row):
    if row is None or row.get('decisionSource') != 'search':
        return 'unlogged' if row is None else 'otherSource'
    assert row['tacticalEnabled']
    if row['sampleCandidates'] > 0:
        assert row['freshWorlds'] > 0 and not row['samplerExpired']
        return 'scored'
    if row['samplerExpired']:
        assert row['freshWorlds'] > 0
        return 'expired'
    return 'freshUnscored' if row['freshWorlds'] else 'carryOnly'


def run():
    index = json.loads(archive.OUTPUT.read_bytes())
    cases = json.loads(ENDINGS.read_bytes())
    assert cases['census'] == archive.digest(archive.OUTPUT)
    losses = {(r['game'], r['loser'], (r['ply']+1)//2)
              for r in cases['cases'] if r['escapes'] and r['source']=='search'}
    tallies = defaultdict(Counter)
    hit = set()
    seen = set()
    for rel, checksum in index['pins'].items():
        p = ROOT / rel
        if p.name not in ('white.jsonl.gz', 'black.jsonl.gz'):
            continue
        assert archive.digest(p) == checksum
        seat = p.name.split('.')[0]
        last = None
        with gzip.open(p, 'rt') as stream:
            for n, line in enumerate(stream, 1):
                row = json.loads(line)
                assert n == row['decision']
                state = mode(row)
                if state == 'scored':
                    last = n
                    seen.add(p.parent.name)
                if row['decisionSource'] != 'search':
                    continue
                tag = (p.parent.name, seat, n)
                groups = ['all', 'turns1to8' if n<=8 else 'turns9to24' if n<=24 else 'turns25on']
                if tag in losses:
                    groups.append('avoidableTerminalSearch')
                    hit.add(tag)
                for g in groups:
                    tallies[g][state] += 1
                    tallies[g]['searches'] += 1
                    tallies[g]['scoredWithinThreeOwnTurns'] += last is not None and n-last<=2
    assert hit == losses and tallies['all']['searches'] == 52756
    archive.write(OUT, dict(source=archive.digest(Path(__file__)), roster=archive.digest(archive.OUTPUT),
        endings=archive.digest(ENDINGS), games=600, gamesEverScored=len(seen), groups=tallies,
        interpretation='A positive sampleCandidates is written after successful model scoring and tactical selection. Zero can mean all candidates fit, carry filled the request, or timeout. A previous activation is not proof its roots or weights survived. Terminal flags use actual boards after the games.'))


if __name__ == '__main__':
    run()
