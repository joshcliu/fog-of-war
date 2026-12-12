"""Reject stale structures and verify caching changes no snapshot semantics."""
from dataclasses import dataclass
from types import SimpleNamespace

from benchmarks.misty_live_objective.observe import matrix_snapshot
from benchmarks.misty_live_objective_cached.observe import SnapshotReader


def contracts():
    @dataclass(frozen=True)
    class Action:
        name: str
        def uci(self): return self.name

    a, b = Action('a2a3'), Action('b2b3')
    solution = SimpleNamespace(root_ids=[7, 11], strategy_at_root={b: .75, a: .25}, iterations=1, total_tree_nodes=8)
    gadget = SimpleNamespace(_gift=[.1, -.2], _alpha=[.5, .5], follow_probs=lambda: [.2, .9])

    class Engine:
        def __init__(self):
            self.rows = [[(2, .4), (1, -.8)], []]
            self.values = [.1, 1.]
        def tree_kluss_sizes(self): return (8, 3)
        def root_child_values(self, ids, perspective): return self.rows
        def root_node_values(self, ids, perspective): return self.values
        def node_is_terminal(self, rid): return rid == 11

    decodes = []
    def decode(key):
        decodes.append(key)
        return {1: a, 2: b}[key]
    rules = SimpleNamespace(decode_action_key=decode)
    engine = Engine()
    args = (engine, gadget, solution, rules, True)
    reader = SnapshotReader()
    first = reader.read(*args)
    assert first == matrix_snapshot(*args)
    decodes.clear()
    assert reader.read(*args) == first and not decodes
    # New numerical values, priors and policy must never reuse cached values.
    solution.strategy_at_root = {a: .5, b: .5}
    solution.iterations = 32
    engine.rows = [[(2, -.2), (1, .6)], []]
    engine.values = [.2, -.5]
    gadget._gift = [.3, -.1]
    gadget._alpha = [.8, .2]
    second = reader.read(*args)
    assert second != first and second == matrix_snapshot(*args)
    rejected = []
    for defect in ('root_ids', 'actions', 'key_order', 'node_value', 'nonfinite'):
        saved = (solution.root_ids, solution.strategy_at_root, engine.rows, engine.values)
        if defect == 'root_ids': solution.root_ids = [8, 11]
        elif defect == 'actions': solution.strategy_at_root = {a: 1.}
        elif defect == 'key_order': engine.rows = [[(1, .6), (2, -.2)], []]
        elif defect == 'node_value': engine.values = [.7, -.5]
        elif defect == 'nonfinite': engine.rows = [[(2, float('nan')), (1, .6)], []]
        try:
            reader.read(*args)
        except AssertionError:
            rejected.append(defect)
        else:
            raise AssertionError(f'Accepted corrupt {defect}')
        finally:
            solution.root_ids, solution.strategy_at_root, engine.rows, engine.values = saved
    assert len(rejected) == 5
    return dict(passed=True,referenceIdentical=True,terminalRootCovered=True,
        cachedOnlyStructure=True,rejected=rejected)
