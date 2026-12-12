"""Record existing BudgetExpired constructions without replacing exception types.

The bounded solver catches cancellation internally and retains an older complete
solution. Observing construction preserves the reason before that catch discards
it. This is process-local diagnostic instrumentation, never an enabled default.
"""
from contextlib import contextmanager

_ACTIVE = set()
_MISSING = object()


@contextmanager
def observe_budget_errors(runtime):
    cls = runtime.BudgetExpired
    if cls in _ACTIVE:
        raise RuntimeError('Nested cancellation observer')
    own_init = cls.__dict__.get('__init__', _MISSING)
    original = cls.__init__
    records = []

    def record(exc, *args, **kwargs):
        original(exc, *args, **kwargs)
        turn = runtime.CURRENT
        solution = getattr(turn, 'solution', None)
        records.append(dict(reason=str(exc), phase=getattr(turn, 'phase', None),
            savedNodes=getattr(solution, 'total_tree_nodes', None),
            savedIterations=getattr(solution, 'iterations', None)))

    _ACTIVE.add(cls)
    cls.__init__ = record
    try:
        yield records
    finally:
        if own_init is _MISSING:
            del cls.__init__
        else:
            cls.__init__ = own_init
        _ACTIVE.remove(cls)
