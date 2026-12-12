"""Run independent, preinitialized 32-root searches under one actor deadline."""
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def run(payload, case, destination):
    sys.path[:0] = [str(payload / 'correctness/native'), str(payload / 'correctness/source/src'),
                    str(payload / 'runtime/site-packages'), str(payload), str(ROOT)]
    import chess
    import fow_bounded as runtime
    import os
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller

    configure(payload / 'runtime/stockfish', enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1')
    assert set(case) == {'observations','ownMoves','side','ply','clock','seed'}
    players = []
    try:
        for offset in (0, 1000000):
            pl = Controller(case['side']=='white', case['seed'] + offset, catastrophe_shortcircuit=True)
            players.append(pl)
            restore = time.monotonic() + 120
            for ply, obs in enumerate(case['observations']):
                if str(ply-1) in case['ownMoves']:
                    pl.own = chess.Move.from_uci(case['ownMoves'][str(ply-1)])
                pl.accept([obs])
                pl.enum.advance(restore)
                if not pl.enum.native.finished():
                    return dict(status='restore timeout', ply=ply)
            assert pl.history.current == case['observations'][-1] and pl.history.ply == case['ply']
        a, b = players
        assert a.enum.digest == b.enum.digest and a.enum.size == b.enum.size
        if a.enum.size <= 32:
            return dict(status='too few worlds')
        legal = {m.uci() for m in a.history.legal_moves()}
        assert legal == {m.uci() for m in b.history.legal_moves()}
        clock = case['clock']
        total = runtime.budget(clock, 2.)
        start = time.monotonic()
        end = start + total
        first, ra = a.play([], clock, 2.)
        first_time = time.monotonic()-start
        def summarize(move, row):
            return dict(move=move.uci(), error=row['error'], source=row['source'], roots=row['roots'],
                        iterations=row['iterations'], uci=row['uci'], seconds=row['decisionSeconds'])
        first_result = summarize(first, ra)
        assert first.uci() in legal and ra['source']=='search' and ra['error'] is None
        result = dict(status='first only', first=first_result, fallbackMove=first.uci(), total=total,
                      firstTime=first_time, menu=sorted(legal), elapsed=first_time)
        if end-time.monotonic() < first_time+.25:
            return result
        # Charge the second controller to the same absolute clock. Its ordinary
        # search and commit reserves remain inside this cap. Keep the first move.
        with patch.object(runtime, 'budget', lambda *a: max(0., end-time.monotonic()-.12)):
            other, rb = b.play([], clock, 2.)
        elapsed = time.monotonic()-start
        assert other.uci() in legal
        result.update(status='second attempted', second=summarize(other,rb), elapsed=elapsed)
        healthy = (elapsed <= total and rb['error'] is None and rb['source']=='search'
                   and not rb['uci']['restarts'] and not rb['uci']['hardKills'])
        result['usable'] = healthy
        result['additionalBoards'] = len(set(rb['roots'])-set(ra['roots']))
        return result
    finally:
        for pl in players:
            pl.close()


if __name__ == '__main__':
    payload, private, destination = map(Path, sys.argv[1:])
    result = run(payload, json.loads(private.read_text()), destination)
    with destination.open('x') as handle:
        json.dump(result, handle, allow_nan=False)
