"""Same complete-checkpoint observations, with per-solve action decoding cached.

All native child/node values are read anew at each checkpoint. The cache holds
only root identities, terminal flags and action-key permutations, never values,
policies, priors, gifts or a prior turn's state. No playing-policy change.
"""
from contextlib import contextmanager
import math
import os
import time
from unittest.mock import patch

from benchmarks.misty_live_objective.observe import matrix_snapshot as reference


class SnapshotReader:
    def __init__(self):
        self.ids = self.actions = self.native_keys = self.permutations = None
        self.terminal = None

    def read(self, engine, gadget, solution, rules, perspective):
        ids = list(solution.root_ids)
        before = engine.tree_kluss_sizes()
        children = engine.root_child_values(ids, perspective)
        values = engine.root_node_values(ids, perspective)
        assert ids and len(ids) == len(children) == len(values)
        if self.ids is None:
            actions = sorted(solution.strategy_at_root, key=lambda a: a.uci())
            assert actions
            native_keys = [tuple(key for key, value in row) for row in children]
            terminal = [engine.node_is_terminal(rid) for rid in ids]
            permutations = []
            for keys, is_terminal in zip(native_keys, terminal, strict=True):
                if is_terminal:
                    assert not keys
                    permutations.append(())
                else:
                    decoded = [rules.decode_action_key(key) for key in keys]
                    assert len(set(decoded)) == len(decoded) == len(actions)
                    assert set(decoded) == set(actions), 'Root action sets disagree'
                    indices = {action: i for i, action in enumerate(decoded)}
                    permutations.append(tuple(indices[action] for action in actions))
            self.ids, self.actions = tuple(ids), tuple(actions)
            self.native_keys, self.permutations = native_keys, permutations
            self.terminal = terminal
        assert tuple(ids) == self.ids, 'Root identities changed within a solve'
        assert set(solution.strategy_at_root) == set(self.actions), 'Action set changed'
        assert [tuple(key for key, value in row) for row in children] == self.native_keys
        policy = [solution.strategy_at_root[action] for action in self.actions]
        assert all(math.isfinite(p) and p >= 0 for p in policy) and abs(sum(policy)-1) < 1e-8
        rows = []
        for child, value, terminal, order in zip(children, values, self.terminal, self.permutations, strict=True):
            row = [value] * len(policy) if terminal else [child[i][1] for i in order]
            assert all(math.isfinite(v) for v in row)
            assert abs(sum(p*v for p, v in zip(policy, row, strict=True))-value) < 1e-8, 'Snapshot policy/value mismatch'
            rows.append(row)
        assert before == engine.tree_kluss_sizes()
        assert len(gadget._gift) == len(ids) and all(math.isfinite(v) for v in gadget._gift)
        return dict(iterations=solution.iterations, treeNodes=solution.total_tree_nodes,
            actions=[a.uci() for a in self.actions], policy=policy,
            ourActionValues=rows, ourWorldValues=values,
            opponentAlternateValues=list(gadget._gift), alpha=list(gadget._alpha),
            follow=gadget.follow_probs(), rootIds=ids, nativeSizes=list(before),
            stateUnchanged=True, refereeTruthIncluded=False)


@contextmanager
def observe(enabled, *, verify_reference=False, benchmark_reads=0):
    trace = dict(enabled=enabled, readouts=0, readoutSeconds=0., maxReadoutSeconds=0.,
        first=None, last=None, returnedIterations=None, blueprint=None,
        completeCheckpoint=True, decisionChanged=False, referenceMatches=0)
    if not enabled:
        yield trace
        return
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.cfr import gt_cfr
    parent = gt_cfr.ResolveGadget
    wrap, solve, checkpoint = runtime.wrap_eq, engine_v2.solve_multiroot_rust_tree, runtime.checkpoint
    gadgets, engines, context = [], [], {}
    reader = SnapshotReader()

    class Gadget(parent):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            gadgets.append(self)

    def wrapped(engine):
        result = wrap(engine)
        engines.append(result.engine if isinstance(result, runtime.EqProxy) else result)
        return result

    def capture(solution):
        assert len(gadgets) == len(engines) == 1
        arguments = (engines[-1], gadgets[-1], solution, context['rules'], context['perspective'])
        start = time.monotonic()
        row = reader.read(*arguments)
        duration = time.monotonic()-start
        trace['readouts'] += 1
        trace['readoutSeconds'] += duration
        trace['maxReadoutSeconds'] = max(trace['maxReadoutSeconds'], duration)
        assert duration < .1 and trace['readoutSeconds'] < 1., (
            f"Diagnostic readout limit exceeded: individual={duration:.6f} "
            f"cumulative={trace['readoutSeconds']:.6f} count={trace['readouts']}")
        if verify_reference:
            assert row == reference(*arguments), 'Cached/reference snapshot mismatch'
            trace['referenceMatches'] += 1
        if trace['first'] is None:
            trace['first'] = row
        trace['last'] = row
        context['lastSolution'] = solution

    def saved(solution):
        checkpoint(solution)
        capture(solution)

    def inspected(*args, **kwargs):
        context.update(rules=kwargs['rules'], perspective=kwargs['rules'].is_first_player(kwargs['perspective']))
        bp = kwargs['gadget_blueprint']
        trace['blueprint'] = dict(kind=type(bp).__name__, previousValue=getattr(bp, '_prev_value', None),
            carriedValueCount=len(getattr(bp, '_vals', {})), c1Enabled=getattr(bp, '_c1', None),
            severityBoost=float(os.environ.get('FOW_GADGET_SEVERITY_BOOST', '0')))
        result = solve(*args, **kwargs)
        trace['returnedIterations'] = result.iterations
        if runtime.CURRENT is None or not runtime.CURRENT.interrupted:
            capture(result)
        assert trace['last'] is not None and trace['last']['iterations'] == result.iterations
        assert dict(zip(trace['last']['actions'], trace['last']['policy'])) == {
            m.uci(): p for m, p in result.strategy_at_root.items()}
        return result

    with patch.object(gt_cfr, 'ResolveGadget', Gadget), patch.object(runtime, 'wrap_eq', wrapped), \
            patch.object(runtime, 'checkpoint', saved), patch.object(engine_v2, 'solve_multiroot_rust_tree', inspected):
        yield trace
        # Development-only throughput check after the complete controller call.
        # No simulator clock, bot action or performance score depends on it.
        if benchmark_reads:
            assert runtime.CURRENT is None and not trace['decisionChanged']
            arguments = (engines[-1], gadgets[-1], context['lastSolution'], context['rules'], context['perspective'])
            expected = reference(*arguments)
            times = dict(reference=[], cached=[])
            for index in range(4):
                for name in (('reference', 'cached') if index % 2 == 0 else ('cached', 'reference')):
                    fn = reference if name == 'reference' else reader.read
                    start = time.monotonic()
                    for _ in range(benchmark_reads):
                        got = fn(*arguments)
                    elapsed = time.monotonic()-start
                    assert got == expected
                    times[name].append(elapsed)
            trace['benchmark'] = dict(readsPerBlock=benchmark_reads, blocksPerArm=4, seconds=times,
                ratio=sum(times['cached'])/sum(times['reference']), actionUnaffected=True, strengthEvidence=False)
