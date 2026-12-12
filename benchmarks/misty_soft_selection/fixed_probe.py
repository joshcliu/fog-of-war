"""Production argument contract, default-off parity, and retained-policy fixtures."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tree_refinement.configuration import configure
from benchmarks.misty_tree_refinement.trace import Trace, policy_record
from benchmarks.misty_soft_selection.adapter import controller_type, FrozenController


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--case', type=Path, required=True)
    p.add_argument('--mode', choices=('parent', 'off', 'on'), required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--iterations', type=int, required=True)
    p.add_argument('--force-deadline', action='store_true')
    a = p.parse_args()
    m = json.loads(a.manifest.read_text())
    configure(m['stockfish'], m['source'], enabled=True, resolve_throughout=True)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_bridge.adapter import decode
    cls = FrozenController if a.mode == 'parent' else controller_type(a.mode == 'on')
    c = cls(True, a.seed)
    trace = Trace(runtime, a.force_deadline)
    trace.install()
    try:
        case = json.loads(a.case.read_text())
        assert case['side'] == 'white'
        for event in case['events']:
            if event['kind'] == 'own':
                c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic() + 20.)
        assert c.enum.native.finished() and c.enum.snapshot.coverage == 'exact'
        legal = c.history.legal_moves()
        _, pieces = decode(c.history.current)
        engine, strategy = c.strategy._engine, c.strategy
        parameters = dict(iterations=a.iterations, time_budget_seconds=None,
            i_sample_size=strategy._i_sample_size, max_actions=strategy._max_actions,
            kluss_k=strategy._kluss_k, use_rust_eq=strategy._use_rust_eq,
            use_rust_tree=strategy._use_rust_tree)
        assert parameters['kluss_k'] == 2 and parameters['max_actions'] == 1
        assert (engine._kluss_soft is True) == (a.mode == 'on')
        with runtime.Turn(time.monotonic() + 60., time.monotonic() + 50.,
                          len(c.enum.events), c.enum.digest) as turn:
            turn.legal_moves = tuple(legal)
            turn.enumerator = c.enum
            turn.perspective = c.side
            turn.private_king = next(s for s, v in pieces.items()
                                    if v == chess.Piece(chess.KING, c.side))
            move = engine.choose_move(**parameters)
            move = runtime.finish_king_guard(move)
            sol = engine.last_solution
            assert move in legal and turn.king_guard['completed']
            assert all(g['completed'] for g in turn.guards)
            assert sol.total_tree_nodes <= runtime.MAX_TREE_NODES
            if a.force_deadline:
                assert trace.forced_at is not None and turn.interrupted
                assert sol.iterations == trace.forced_at
            else:
                assert sol.iterations == a.iterations and not turn.interrupted
            vm = next(line for line in Path('/proc/self/status').read_text().splitlines()
                      if line.startswith('VmSize:'))
            virtual = int(vm.split()[1]) * 1024
            assert virtual < 6 * 1024**3
            print(json.dumps(dict(result=dict(move=move.uci(), solution=policy_record(sol),
                rng=repr(engine.rng.getstate()), roots=engine.last_root_fens,
                riskCounts=turn.king_guard['counts'], riskValues=turn.king_guard['values']),
                parameters=parameters, softNeighborhood=a.mode == 'on',
                virtualBytes=virtual, interrupted=turn.interrupted, trace=trace.report()),
                sort_keys=True), flush=True)
    finally:
        trace.close()
        c.close()


if __name__ == '__main__':
    main()
