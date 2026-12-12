"""Common probe-only instrumentation; no randomness, values or moves changed."""
import time


class Trace:
    def __init__(self, runtime, force=False):
        self.runtime = runtime
        self.force = force
        self.forced_at = None
        self.operations = {}
        self.checkpoints = []
        self.original_getattr = runtime.EqProxy.__getattr__
        self.original_checkpoint = runtime.checkpoint
        self.turn = None

    def install(self):
        def get(proxy, name):
            target = self.original_getattr(proxy, name)
            if not callable(target) or not (name in ('select_leaf', 'expand_node') or name.startswith('equilibrium_pass')):
                return target
            def invoke(*args, **kwargs):
                stats = self.operations.setdefault(name, dict(calls=0, completed=0, none=0, seconds=0.))
                stats['calls'] += 1
                start = time.monotonic()
                try:
                    result = target(*args, **kwargs)
                    stats['completed'] += 1
                    stats['none'] += result is None
                    return result
                finally:
                    stats['seconds'] += time.monotonic()-start
            return invoke
        def checkpoint(solution):
            self.original_checkpoint(solution)
            self.turn = self.runtime.CURRENT
            policy = {m.uci(): p for m,p in solution.strategy_at_root.items()}
            before = self.checkpoints[-1]['policy'] if self.checkpoints else policy
            l1 = sum(abs(policy.get(k,0.)-before.get(k,0.)) for k in policy.keys() | before.keys())
            expansions = self.operations.get('expand_node',{}).get('completed',0)
            self.checkpoints.append(dict(iterations=solution.iterations,
                nodes=solution.total_tree_nodes, expansions=expansions, policy=policy, l1=l1))
            if self.force and self.forced_at is None and expansions >= 100:
                self.forced_at = solution.iterations
                self.turn.search_deadline = time.monotonic()
                self.runtime.check()
        self.runtime.EqProxy.__getattr__ = get
        self.runtime.checkpoint = checkpoint

    def report(self):
        return dict(operations=self.operations, checkpoints=self.checkpoints,
            forcedAt=self.forced_at,
            nodeCeilingFrozen=bool(getattr(self.turn,'issue5_growth_frozen',False)))

    def close(self):
        self.runtime.EqProxy.__getattr__ = self.original_getattr
        self.runtime.checkpoint = self.original_checkpoint
