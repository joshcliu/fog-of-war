"""Actual native solver fixtures: below-cap parity, capacity stop, and saved policy."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tree_refinement.configuration import configure
from benchmarks.misty_tree_refinement.trace import Trace, policy_record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stockfish', required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--case', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--iterations', type=int, required=True)
    parser.add_argument('--tree-refinement', action='store_true')
    parser.add_argument('--resolve-throughout', action='store_true')
    parser.add_argument('--force-deadline', action='store_true')
    args = parser.parse_args()
    configure(args.stockfish, args.source, enabled=args.tree_refinement,
              resolve_throughout=args.resolve_throughout)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_deadline_contract.adapter import Controller
    from benchmarks.misty_bridge.adapter import decode
    case = json.loads(args.case.read_text())
    controller = Controller(case['side'] == 'white', args.seed)
    trace = Trace(runtime, args.force_deadline)
    trace.install()
    try:
        for event in case['events'][:4]:
            if event['kind'] == 'own':
                controller.own = chess.Move.from_uci(event['ownMove'])
            controller.accept([event['observation']])
        controller.enum.advance(time.monotonic() + 10.)
        assert controller.enum.native.finished() and controller.enum.size > 32
        legal = controller.history.legal_moves()
        _, pieces = decode(controller.history.current)
        engine = controller.strategy._engine
        with runtime.Turn(time.monotonic() + 60., time.monotonic() + 50.,
                          len(controller.enum.events), controller.enum.digest) as turn:
            turn.legal_moves = tuple(legal)
            turn.enumerator = controller.enum
            turn.perspective = controller.side
            turn.private_king = next(s for s, p in pieces.items()
                                    if p == chess.Piece(chess.KING, controller.side))
            move = engine.choose_move(iterations=args.iterations, time_budget_seconds=None,
                i_sample_size=32, max_actions=0, use_rust_tree=True, legal_moves=legal)
            move = runtime.finish_king_guard(move)
            assert move in legal and turn.king_guard['completed']
            assert all(g['completed'] for g in turn.guards)
            solution = engine.last_solution
            assert solution.total_tree_nodes <= runtime.MAX_TREE_NODES
            if args.force_deadline:
                assert trace.forced_at is not None and turn.interrupted
                assert solution.iterations == trace.forced_at, 'Lost last completed policy'
            output = dict(result=dict(move=move.uci(), solution=policy_record(solution),
                rng=repr(engine.rng.getstate()), roots=engine.last_root_fens,
                riskCounts=turn.king_guard['counts'], riskValues=turn.king_guard['values'],
                retainedStage=turn.completed_move.stage),
                interrupted=turn.interrupted, trace=trace.report())
            print(json.dumps(output, sort_keys=True), flush=True)
    finally:
        trace.close()
        controller.close()


if __name__ == '__main__':
    main()
