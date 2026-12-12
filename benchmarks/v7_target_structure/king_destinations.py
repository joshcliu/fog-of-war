"""How tightly could the eventual winner locate the king before its last move?"""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

from benchmarks.v7_target_structure import twin_histories as archive
from benchmarks.v7_target_structure.terminal_defenses import OUT as ENDINGS
from benchmarks.v7_alias_attack.local_check import referee


OUT = archive.ROOT / 'results/local-v7-terminal-king-location-2026-11-27.json'


def location_history(private_views, defender_white):
    start = 4 if defender_white else 60
    symbol = 'K' if defender_white else 'k'
    possible = {start}
    last_sight = None
    for ply, view in enumerate(private_views):
        defender_just_moved = ply > 0 and (ply % 2 == 1) == defender_white
        if defender_just_moved:
            reachable = set(possible)
            for square in possible:
                reachable.update(referee.chess.SquareSet(referee.chess.BB_KING_ATTACKS[square]))
            if start in possible:
                reachable.update((start-2, start+2))
            possible = reachable
        if symbol in view:
            assert view.count(symbol) == 1 and view.index(symbol) in possible
            possible = {view.index(symbol)}
            last_sight = ply
        else:
            possible = {square for square in possible if view[square] == '?'}
        assert possible
        yield possible, last_sight


def run():
    base = json.loads(archive.OUTPUT.read_bytes())
    paths = {Path(p).parent.name: archive.ROOT/p for p in base['pins'] if p.endswith('replay.json.gz')}
    assert len(paths) == 600
    endings = json.loads(ENDINGS.read_bytes())
    rows = []
    for c in endings['cases']:
        if not (c['escapes'] and c['source'] == 'search' and c['kingMoved'] and not c['alreadyAttacked']):
            continue
        path = paths[c['game']]
        assert archive.digest(path) == base['pins'][str(path.relative_to(archive.ROOT))]
        with gzip.open(path,'rt') as handle:
            frames = json.load(handle)['frames']
        defender_white = c['loser'] == 'white'
        winner = 'black' if defender_white else 'white'
        # Exclude the last attacking move and the subsequent losing king step.
        prefix = frames[:-2]
        assert prefix and (prefix[-1]['ply'] % 2 == 1) == defender_white
        private = [f[winner] for f in prefix]
        symbol = 'K' if defender_white else 'k'
        locations = list(location_history(private, defender_white))
        for frame, (possible, _) in zip(prefix,locations,strict=True):
            assert frame['board'].index(symbol) in possible
        possible, last_sight = locations[-1]
        rows.append(dict(game=c['game'], attackingSeat=winner, originCount=len(possible),
                         squareVisible=symbol in private[-1], lastSeenPly=last_sight,
                         ply=prefix[-1]['ply'], sourceLocation=sorted(possible)))
    counts = Counter(r['originCount'] for r in rows)
    assert len(rows) == 219
    result = dict(source=archive.digest(Path(__file__)), endings=archive.digest(ENDINGS),
                  archive=archive.digest(archive.OUTPUT), games=len(rows),
                  visible=sum(r['squareVisible'] for r in rows), exact=counts[1],
                  atMostFour=sum(n for k,n in counts.items() if k<=4),
                  median=median(r['originCount'] for r in rows), counts=counts, cases=rows,
                  interpretation='Each retained square is a possible king origin under a conservative visibility-and-motion filter. The count may include positions ruled out by full private replay. Bounded only by own visibility, known start, stay/one-step/castling reach. Referee king positions validate containment after prediction only. This is a selected terminal sample, not a live success rate.')
    archive.write(OUT,result)
    print({k:v for k,v in result.items() if k in ('games','visible','exact','atMostFour','median')})


if __name__=='__main__':
    run()
