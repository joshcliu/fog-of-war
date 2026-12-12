"""Fixed-work V7 controller/guard identity with and without diagnostic timers."""
import argparse
import gc
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_deadline_contract.adapter import configure, Controller
from benchmarks.misty_native_timing_v3.trace import Tracer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stockfish', required=True)
    parser.add_argument('--case', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--instrumented', action='store_true')
    parser.add_argument('--coalesced-kluss', action='store_true')
    a = parser.parse_args()
    configure(a.stockfish)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_bridge.adapter import decode
    if a.coalesced_kluss:
        runtime.ENABLE_COALESCED_KLUSS = True
    case = json.loads(a.case.read_text())
    c = Controller(case['side']=='white', a.seed)
    tracer = Tracer()
    if a.instrumented:
        tracer.install(c)
    try:
        for event in case['events'][:4]:
            if event['kind']=='own':
                c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+10.)
        assert c.enum.native.finished() and c.enum.size>32
        legal = c.history.legal_moves()
        _, pieces = decode(c.history.current)
        engine = c.strategy._engine
        with runtime.Turn(time.monotonic()+60., time.monotonic()+59.,
                          len(c.enum.events), c.enum.digest) as turn:
            turn.legal_moves = tuple(legal)
            turn.enumerator = c.enum
            turn.perspective = c.side
            turn.private_king = next(s for s,p in pieces.items() if p==chess.Piece(chess.KING,c.side))
            move = engine.choose_move(iterations=8, time_budget_seconds=None,
                i_sample_size=32, max_actions=0, use_rust_tree=True, legal_moves=legal)
            move = runtime.finish_king_guard(move)
            assert move in legal
            assert not turn.interrupted and all(g['completed'] for g in turn.guards)
            assert turn.king_guard['completed']
            solution = engine.last_solution
            print(json.dumps(dict(move=move.uci(), roots=solution.n_roots,
                iterations=solution.iterations, policy={m.uci():p for m,p in solution.strategy_at_root.items()},
                treeNodes=solution.total_tree_nodes, rng=repr(engine.rng.getstate()),
                riskCounts=turn.king_guard['counts'], riskValues=turn.king_guard['values'],
                retainedStage=turn.completed_move.stage), sort_keys=True), flush=True)
    finally:
        if a.instrumented:
            gc.callbacks.remove(tracer.gc_callback)
        c.close()


if __name__ == '__main__':
    main()
