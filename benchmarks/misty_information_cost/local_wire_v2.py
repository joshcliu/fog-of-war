"""Explicit Mac research adapter; only the information-cost arm differs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


FEATURE_KEYS = ('FOW_EQ_SEED_ONCE', 'FOW_EQ_CF_REACH', 'FOW_INFORMATION_COST')


def expected_flags(enabled):
    return dict(zip(FEATURE_KEYS, ('1', '1', '1' if enabled else '0')))


def current_flags():
    return {key: os.environ.get(key) for key in FEATURE_KEYS}


def configured_environment(setup, stockfish, enabled):
    # The shared base intentionally clears FOW_* settings. Set opt-ins only
    # after that reset, and capture the actual environment used by the solver.
    setup(stockfish)
    os.environ.update(expected_flags(enabled))
    assert current_flags() == expected_flags(enabled)
    return current_flags()


def main():
    if sys.platform != 'darwin':
        raise ValueError('Registered Mac adapter only')
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--arm', choices=('cost', 'parent'), required=True)
    parser.add_argument('--cost-plan', type=Path, required=True)
    parser.add_argument('--identity-output', type=Path, required=True)
    args, rest = parser.parse_known_args()
    plan = json.loads(args.cost_plan.read_text())
    source = ROOT/plan['candidateSource' if args.arm == 'cost' else 'parentSource']
    native = ROOT/plan['native']
    sys.path[:0] = [str(native), str(source/'src'), str(ROOT)]
    import fow_rust.fow_rust as native_module
    import fow_chess.cfr.gt_cfr as solver
    import fow_chess.engine_v2 as engine_module
    actual = [Path(native_module.__file__).resolve(), Path(solver.__file__).resolve(),
              Path(engine_module.__file__).resolve()]
    assert actual[0].is_relative_to(native.resolve())
    assert all(p.is_relative_to(source.resolve()) for p in actual[1:])
    hashes = {str(p.relative_to(ROOT)): sha(p) for p in actual}
    assert all(plan['hashes'][p] == h for p, h in hashes.items())
    identity = dict(arm=args.arm, hashes=hashes, costEnabled=args.arm == 'cost',
        seedOnce=True, counterfactualReach=True, privateCastling=True, defaultChanged=False)


    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_idle_budget.policy import Controller as Parent

    class Audited(Parent):
        def __init__(self, *a, **kw):
            assert current_flags() == expected_flags(args.arm == 'cost')
            super().__init__(*a, **kw)

        def play(self, *a, **kw):
            assert current_flags() == expected_flags(args.arm == 'cost')
            engine = self.strategy._engine
            # A book/empty turn must not report the preceding turn's objective.
            engine.last_information_cost = None
            previous = engine.gadget_blueprint._prev_value
            move, row = super().play(*a, **kw)
            state = engine.last_information_cost
            report = dict(enabled=args.arm == 'cost', state=state, runtimeFlags=current_flags(),
                          previousValueBefore=previous,
                          previousValueAfter=engine.gadget_blueprint._prev_value)
            if state is not None and state.get('applied'):
                report['pricedRoots'] = list(engine.last_root_fens)
                if 'physicalRootValue' in state:
                    solution = engine.last_solution
                    report['policy'] = {m.uci(): p for m, p in solution.strategy_at_root.items()}
                    report['actionValues'] = {m.uci(): v for m, v in solution.action_values_at_root.items()}
            row['informationCost'] = report
            return move, row

    adapter.Controller = Audited
    def setup(sf):
        flags = configured_environment(lambda path: configure(path, enabled=True), sf, args.arm == 'cost')
        identity['runtimeFlags'] = flags
        args.identity_output.write_text(json.dumps(identity, indent=2)+'\n')
    adapter.configure = setup
    sys.argv = [adapter.__file__, *rest]
    with patch.object(Path, 'read_text', portable_read):
        adapter.main()


if __name__ == '__main__':
    main()
