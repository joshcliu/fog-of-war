"""Private-only JSON interface around the unchanged frozen v5 payload.

The actor receives observations and its OWN actions on stdin. It has no replay,
referee board, opponent action, parent identifier or outcome input.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import time


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def serve(module):
    import chess
    p = argparse.ArgumentParser()
    for flag in ('bounded', 'king-guard', 'deadline-contract'):
        p.add_argument('--'+flag, action='store_true')
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--stockfish', type=Path, required=True)
    p.add_argument('--metrics', type=Path, required=True)
    a = p.parse_args()
    module.configure(a.stockfish)
    init = json.loads(sys.stdin.readline())
    assert set(init) == {'side'} and init['side'] in ('white', 'black')
    side = init['side'] == 'white'
    c = module.Controller(side, a.seed)
    pending = []; restored = False

    def state():
        return dict(ply=c.history.ply, observation=c.history.current,
                    legal=sorted(m.uci() for m in c.history.legal_moves()),
                    digest=c.enum.digest, endpoint=len(c.enum.events),
                    worlds=c.enum.size, complete=c.enum.native.finished(),
                    side=init['side'], pid=os.getpid())

    def reply(x):
        print(json.dumps(x, allow_nan=False), flush=True)

    reply(dict(ready=True, pid=os.getpid()))
    try:
        for line in sys.stdin:
            request = json.loads(line); op = request['op']; started = time.monotonic()
            if op == 'restore':
                assert not restored and set(request) == {'op', 'observations', 'ownMoves', 'seconds'}
                observations, moves = request['observations'], request['ownMoves']
                assert 0 < request['seconds'] <= 120 and observations
                end = started+request['seconds']; used = set(); updates = []
                for ply, text in enumerate(observations):
                    assert len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk')
                    if ply and ((ply % 2 == 1) == side):
                        key = str(ply-1); c.own = chess.Move.from_uci(moves[key]); used.add(key)
                        assert c.own in c.history.legal_moves()
                    c.accept([text])
                    c.enum.advance(end)
                    assert c.enum.native.finished(), 'History reconstruction exceeded cap; no retry'
                    updates.append(dict(ply=ply, worlds=c.enum.size, digest=c.enum.digest))
                assert used == set(moves) and c.own is None
                restored = True
                reply(dict(**state(), restoreSeconds=time.monotonic()-started,
                           transcriptSha256=digest(dict(observations=observations, ownMoves=moves)), updates=updates))
            elif op == 'force':
                assert restored and not pending and set(request) == {'op', 'move'}
                move = chess.Move.from_uci(request['move'])
                assert (c.history.ply % 2 == 0) == side and move in c.history.legal_moves()
                assert c.own is None
                c.own = move; reply(dict(forced=move.uci(), ply=c.history.ply))
            elif op == 'observe':
                assert restored and set(request) == {'op', 'observation'}
                text = request['observation']
                assert len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk')
                pending.append(text); reply(dict(queued=len(pending)))
            elif op == 'play':
                assert restored and set(request) == {'op', 'clock', 'increment', 'iterations'}
                assert request['iterations'] in (None, 16)
                move, row = c.play(pending, request['clock'], request['increment'], request['iterations'])
                pending.clear()
                assert move is not None
                solution = c.strategy._engine.last_solution
                fixed = (dict(policy={m.uci(): p for m,p in solution.strategy_at_root.items()},
                              value=solution.value_at_root, iterations=solution.iterations)
                         if request['iterations'] is not None and solution is not None else None)
                reply(dict(move=move.uci(), row=row, fixedSearch=fixed,
                           seconds=time.monotonic()-started, **state()))
            elif op == 'close':
                assert set(request) == {'op'}; reply(dict(closed=True)); break
            else:
                raise ValueError('Unknown private actor operation')
    finally:
        c.close()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--payload', type=Path, required=True)
    ap.add_argument('--seed', type=int, required=True); ap.add_argument('--metrics', type=Path, required=True)
    a = ap.parse_args(); root = a.payload.resolve()
    # Reuse the real launch/configuration/repair chain. Only its stdin protocol
    # main is replaced; frozen Controller.play and native code remain unchanged.
    sys.path[:0] = [str(root), str(root/'correctness/source/src'), str(root/'runtime/site-packages')]
    sys.dont_write_bytecode = True
    from benchmarks.misty_deadline_contract import adapter
    adapter.main = lambda: serve(adapter)
    sys.argv = [str(root/'launch.py'), '--seed', str(a.seed), '--metrics', str(a.metrics.resolve())]
    runpy.run_path(str(root/'launch.py'), run_name='__main__')


if __name__ == '__main__': main()
