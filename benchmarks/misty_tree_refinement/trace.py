"""Diagnostic-only completed snapshots and actual native-capacity exceptions."""
import hashlib
import json
import time


def policy_record(solution):
    return dict(iterations=solution.iterations, roots=solution.n_roots,
                rootIds=solution.root_ids, treeNodes=solution.total_tree_nodes,
                policy={m.uci(): p for m, p in solution.strategy_at_root.items()},
                values={m.uci(): v for m, v in solution.action_values_at_root.items()})


class Trace:
    def __init__(self, runtime, force_deadline=False):
        self.runtime = runtime
        self.force_deadline = force_deadline
        self.snapshots = []
        self.capacity_exceptions = []
        self.turn = None
        self.forced_at = None
        self.original_checkpoint = runtime.checkpoint
        self.original_getattr = runtime.EqProxy.__getattr__

    def install(self):
        runtime = self.runtime

        def checkpoint(solution):
            self.original_checkpoint(solution)
            turn = runtime.CURRENT
            self.turn = turn
            record = policy_record(solution)
            digest = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
            frozen = bool(getattr(turn, 'growth_frozen', False))
            self.snapshots.append(dict(iterations=solution.iterations,
                treeNodes=solution.total_tree_nodes, policyDigest=digest, frozen=frozen))
            if frozen:
                assert solution.total_tree_nodes == turn.growth_frozen_nodes, 'Tree grew after freeze'
            if (self.force_deadline and frozen and self.forced_at is None
                    and solution.iterations > turn.growth_frozen_after_checkpoint + 32):
                # Controlled fixture only: a real deadline check must return this
                # completed snapshot. The ordinary final commit reserve stays intact.
                self.forced_at = solution.iterations
                turn.search_deadline = time.monotonic()
                runtime.check()

        def traced_getattr(proxy, name):
            result = self.original_getattr(proxy, name)
            if not callable(result) or name not in ('expand_node', 'add_root_from_fen'):
                return result

            def call(*args, **kwargs):
                try:
                    return result(*args, **kwargs)
                except runtime.BudgetExpired as error:
                    if str(error) == 'bounded tree capacity':
                        self.turn = runtime.CURRENT
                        self.capacity_exceptions.append(dict(
                            operation=name, nodes=int(proxy.engine.tree_kluss_sizes()[0])))
                    raise
            return call

        runtime.checkpoint = checkpoint
        runtime.EqProxy.__getattr__ = traced_getattr

    def report(self):
        turn = self.turn
        return dict(capacityExceptions=list(self.capacity_exceptions),
                    snapshots=list(self.snapshots), forcedAt=self.forced_at,
                    frozen=bool(getattr(turn, 'growth_frozen', False)),
                    frozenNodes=getattr(turn, 'growth_frozen_nodes', None),
                    frozenAfterCheckpoint=getattr(turn, 'growth_frozen_after_checkpoint', None))

    def close(self):
        self.runtime.checkpoint = self.original_checkpoint
        self.runtime.EqProxy.__getattr__ = self.original_getattr
