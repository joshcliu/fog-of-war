"""Describe private opening signals in the completed pilot and two timed v7 archives."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, digest, referee, write
from benchmarks.v7_shadow_reply.forecast import reconstruct


def load_game(path):
    with gzip.open(path, 'rt') as stream:
        return json.load(stream)


def summarize(paths):
    groups = {}
    first_moves = Counter()
    for path in paths:
        g = load_game(path)
        f = g['frames']
        assert len(f)>=4
        first, second, reply = (f[i]['move'] for i in (1,2,3))
        key = ' '.join((first,second))
        stats = groups.setdefault(key,dict(games=0,whiteReplies=Counter(),blackPoints=0.,
                                         unchangedWhiteView=0, nextBlackMoves=Counter()))
        first_moves[first] += 1
        stats['games'] += 1
        stats['whiteReplies'][reply] += 1
        stats['unchangedWhiteView'] += int(f[1]['white']==f[2]['white'])
        if len(f)>4:
            stats['nextBlackMoves'][reply+' '+f[4]['move']] += 1
        result = g['result'] if 'result' in g else g['outcome']['result']
        stats['blackPoints'] += .5 if result=='1/2-1/2' else int(result=='0-1')
    return dict(firstMoves=first_moves,groups=groups,
                hashes={str(p.relative_to(ROOT)):digest(p) for p in paths})


if __name__=='__main__':
    d = ROOT/'results/local-v7-natural-opening-best-response-2026-11-27-v1'
    existing = json.loads((ROOT/'results/local-v7-natural-opener-census-2026-11-27-v1.json').read_bytes())
    known = [ROOT/r['path'] for r in existing['games']]
    bench = ROOT/'results/sketch5-v8-white-sighting-rc2-2026-11-24-v1'
    assert json.loads((bench/'protocol.json').read_bytes())['release']==digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    original_seeds = {r['seed'] for r in existing['games']}
    other = []
    for p in sorted((bench/'direct').glob('direct-v7-*-v7-white/spec.json')):
        spec=json.loads(p.read_bytes())
        assert spec['arm']==spec['opponent']=='v7'
        if not spec['opening']:
            assert spec['seed'] not in original_seeds
            other.append(p.with_name('replay.json.gz'))
    assert len({p.parent.name for p in other})==len(other)>0
    example = next(p for p in known if [f['move'] for f in load_game(p)['frames'][1:5]]==
                   ['e2e4','d7d5','e4d5','d8d5'])
    prefix = load_game(example)['frames'][:5]
    # Bound without sampling: the known own moves branch once, the two hidden
    # opposing plies cannot make a million trajectories from the initial board.
    paths = reconstruct('white',[f['white'] for f in prefix],['e2e4',None,'e4d5',None],1000000,0)
    queen = Counter()
    for path in paths:
        square, = path.board.pieces(referee.chess.QUEEN,referee.chess.BLACK)
        queen[referee.chess.square_name(square)]+=1
    report = dict(localControl=summarize(sorted(d.glob('test/*-native-1/game.json.gz'))),
                  localChallenger=summarize(sorted(d.glob('test/*-candidate-1/game.json.gz'))),
                  timedCensus=summarize(known),secondTimedArchive=summarize(other),
                  whiteThirdTurnAfterExchange=dict(source=str(example.relative_to(ROOT)),
                      trajectories=len(paths),blackQueenSquares=queen,
                      seesD5=prefix[-1]['white'][referee.chess.D5]!='?'))
    write(d/'opening-sights.json',report)
