"""Read-only cost telemetry, including the parent's invalid-tree containment."""
from benchmarks.misty_information_cost.local_wire_v2 import current_flags, expected_flags


def audited_controller(parent, enabled):
    class Audited(parent):
        def __init__(self, *args, **kwargs):
            assert current_flags() == expected_flags(enabled)
            super().__init__(*args, **kwargs)

        def play(self, *args, **kwargs):
            assert current_flags() == expected_flags(enabled)
            engine = self.strategy._engine
            engine.last_information_cost = None
            previous = engine.gadget_blueprint._prev_value
            move, row = super().play(*args, **kwargs)
            state = engine.last_information_cost
            error = row.get('error')
            invalidated = isinstance(error, str) and error.startswith('search integrity: ')
            if invalidated:
                # The parent has already rejected the tree and its checkpoint.
                # Cost partitions from that tree cannot describe a played policy.
                assert row['source'] == 'emergency'
                assert engine.last_solution is None and engine.last_root_fens is None
                assert engine._eq_engine is None
                state = None
            report = dict(enabled=enabled, state=state, runtimeFlags=current_flags(),
                          previousValueBefore=previous,
                          previousValueAfter=engine.gadget_blueprint._prev_value)
            if invalidated:
                report['invalidatedTree'] = True
            elif state is not None and state.get('applied'):
                report['pricedRoots'] = list(engine.last_root_fens)
                if 'physicalRootValue' in state:
                    solution = engine.last_solution
                    report['policy'] = {m.uci(): p for m, p in solution.strategy_at_root.items()}
                    report['actionValues'] = {m.uci(): v for m, v in solution.action_values_at_root.items()}
            row['informationCost'] = report
            return move, row

    return Audited
