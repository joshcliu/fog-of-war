"""Read-only last-pass objective trace, isolated from playing controllers."""
from contextlib import contextmanager
import time


@contextmanager
def observe(iterations):
    import fow_bounded as runtime
    import fow_chess.cfr.gt_cfr as solver

    original_proxy, original_gadget = runtime.EqProxy, solver.ResolveGadget
    trace = dict(passes=0, last=None, readoutSeconds=0., gadgets=[])

    class Gadget(original_gadget):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            trace['gadgets'].append(self)

    class Proxy(original_proxy):
        def __getattr__(self, name):
            call = super().__getattr__(name)
            if name not in ('equilibrium_pass_merged_weighted', 'equilibrium_pass_weighted',
                            'equilibrium_pass_weighted_values'):
                return call

            def wrapped(roots, perspective, weights):
                trace['passes'] += 1
                if trace['passes'] == iterations:
                    started = time.monotonic()
                    root_ids = list(roots)
                    infos = [self.engine.node_infoset(root) for root in root_ids]
                    assert len(set(infos)) == 1
                    keys = sorted({key for root in root_ids for key in self.engine.node_children(root)[0]})
                    trace['last'] = dict(method=name, rootIds=root_ids, weights=list(weights),
                        beforePolicy=list(zip(keys, self.engine.current_strategy(infos[0], keys))),
                        beforeWorldValues=self.engine.root_child_values(root_ids, perspective))
                    trace['readoutSeconds'] += time.monotonic()-started
                return call(roots, perspective, weights)
            return wrapped

    runtime.EqProxy, solver.ResolveGadget = Proxy, Gadget
    try:
        yield trace
    finally:
        runtime.EqProxy, solver.ResolveGadget = original_proxy, original_gadget
