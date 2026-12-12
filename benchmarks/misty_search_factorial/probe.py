"""Four-arm mechanism, checkpoint, and teacher-forced private-history probes.

All engine work belongs to the registered remote worker. Fixed-work probes use
generous fixture deadlines and are explicitly not game-strength measurements.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_search_factorial.commands import ARMS, configure_arm
from benchmarks.misty_soft_selection.guard_contract import audit_row
from benchmarks.misty_supervised.validate import validate
from benchmarks.misty_tree_refinement.trace import Trace, policy_record


def fixed(controller, runtime, case, args):
    import chess
    from benchmarks.misty_bridge.adapter import decode
    for event in case['events']:
        if event['kind'] == 'own':
            controller.own = chess.Move.from_uci(event['ownMove'])
        controller.accept([event['observation']])
    controller.enum.advance(time.monotonic() + 20.)
    assert controller.enum.native.finished() and controller.enum.snapshot.coverage == 'exact'
    legal = controller.history.legal_moves()
    _, pieces = decode(controller.history.current)
    engine, strategy = controller.strategy._engine, controller.strategy
    parameters = dict(iterations=args.iterations, time_budget_seconds=None,
        i_sample_size=strategy._i_sample_size,
        max_actions=strategy._max_actions,
        kluss_k=strategy._kluss_k, use_rust_eq=strategy._use_rust_eq,
        use_rust_tree=strategy._use_rust_tree)
    extra = {}
    if args.capacity_fixture:
        # Match the previously validated capacity regression exactly. The
        # production KLUSS filter can stall before capacity, confounding this
        # test. max_actions controls purification, not tree expansion breadth.
        parameters.update(i_sample_size=32, max_actions=0, kluss_k=None,
                          use_rust_eq=False, use_rust_tree=True)
        extra['legal_moves'] = legal
    trace = Trace(runtime)
    trace.install()
    original = runtime.checkpoint
    forced = []

    def checkpoint(solution):
        original(solution)
        if args.force_deadline and not forced and solution.iterations >= 32:
            forced.append(policy_record(solution))
            runtime.CURRENT.search_deadline = time.monotonic()
            runtime.check()

    runtime.checkpoint = checkpoint
    try:
        with runtime.Turn(time.monotonic() + 60., time.monotonic() + 50.,
                          len(controller.enum.events), controller.enum.digest) as turn:
            turn.legal_moves = tuple(legal)
            turn.enumerator = controller.enum
            turn.perspective = controller.side
            turn.private_king = next(s for s, p in pieces.items()
                                    if p == chess.Piece(chess.KING, controller.side))
            move = runtime.finish_king_guard(engine.choose_move(**parameters, **extra))
            solution = policy_record(engine.last_solution)
            assert move in legal and turn.king_guard['completed']
            assert solution['treeNodes'] <= runtime.MAX_TREE_NODES
            virtual = int(Path('/proc/self/statm').read_text().split()[0]) * os.sysconf('SC_PAGE_SIZE')
            assert virtual < 6 * 1024**3
            assert all(g['completed'] or g['input'] == g['output'] for g in turn.guards)
            if args.force_deadline:
                assert forced and turn.interrupted and solution == forced[0]
            return dict(arm=args.arm, parameters=parameters, capacityFixture=args.capacity_fixture,
                explicitLegalMoveMask=[m.uci() for m in legal] if args.capacity_fixture else None,
                result=dict(move=move.uci(), solution=solution, roots=engine.last_root_fens,
                    rng=repr(engine.rng.getstate()), riskCounts=turn.king_guard['counts'],
                    riskValues=turn.king_guard['values']),
                trace=trace.report(), interrupted=turn.interrupted, virtualBytes=virtual,
                forcedCheckpoint=forced[0] if forced else None,
                strengthEvidence=False)
    finally:
        trace.close()


def private(controller, case, output):
    import chess
    expected = validate(case)
    rows, pending = [], []
    with (output / 'decisions.jsonl').open('x') as stream:
        for event in case['events']:
            if event['kind'] == 'own':
                # Force the recorded own move, never the counterfactual choice.
                controller.own = chess.Move.from_uci(event['ownMove'])
            pending.append(event['observation'])
            if 'clock' not in event:
                continue
            move, row = controller.play(pending, event['clock'], case['increment'])
            pending.clear()
            rows.append(row)
            stream.write(json.dumps(row) + '\n')
            stream.flush()
            assert move in controller.history.legal_moves()
            assert row['snapshot']['endpoint'] == row['endpoint'] == len(controller.enum.events)
            assert row['snapshot']['digest'] == row['digest'] == controller.enum.digest
            assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
            assert row['virtualBytes'] < 6 * 1024**3 and row['treeNodes'] <= 8192
            audit_row(row)
    assert len(rows) == expected
    return dict(decisions=len(rows), emergencies=sum(r['source'] == 'emergency' for r in rows),
                maxOverrun=max(r['decisionSeconds'] - r['budgetSeconds'] for r in rows),
                iterations=sum(r['iterations'] for r in rows),
                treeNodes=sum(r['treeNodes'] for r in rows), strengthEvidence=False)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--parent', type=Path, required=True)
    p.add_argument('--refinement', type=Path, required=True)
    p.add_argument('--arm', choices=ARMS, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--case', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--iterations', type=int, default=1024)
    p.add_argument('--capacity-fixture', action='store_true')
    p.add_argument('--force-deadline', action='store_true')
    p.add_argument('--private', action='store_true')
    args = p.parse_args()
    if args.capacity_fixture and (args.private or args.force_deadline):
        raise ValueError('Capacity regression parameters cannot enter production-scope probes')
    args.output.mkdir(parents=True, exist_ok=False)
    cls = configure_arm(json.loads(args.parent.read_text()),
                        json.loads(args.refinement.read_text()), args.arm)
    import fow_bounded as runtime
    case = json.loads(args.case.read_text())
    controller = cls(case['side'] == 'white', args.seed)
    try:
        assert bool(getattr(runtime, 'ENABLE_TREE_REFINEMENT', False)) == ('R' in args.arm)
        assert (controller.strategy._engine._kluss_soft is True) == ('S' in args.arm)
        result = (private(controller, case, args.output) if args.private
                  else fixed(controller, runtime, case, args))
        (args.output / 'report.json').write_text(json.dumps(result, indent=2) + '\n')
    finally:
        controller.close()


if __name__ == '__main__':
    main()
