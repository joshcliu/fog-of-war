"""Observe existing stop exceptions without changing their type or handling."""
from contextlib import contextmanager
import resource
import time
from unittest.mock import patch


@contextmanager
def observe_expiry(runtime, events):
    original = runtime.BudgetExpired.__init__

    def initialize(error, *args):
        original(error, *args)
        turn = runtime.CURRENT
        events.append(dict(reason=str(error), phase=getattr(turn, 'phase', None)))

    with patch.object(runtime.BudgetExpired, '__init__', initialize):
        yield


def observed_controller(parent):
    class Observed(parent):
        def play(self, *args, **kwargs):
            import fow_bounded as runtime
            events = []
            before = resource.getrusage(resource.RUSAGE_SELF)
            start = time.monotonic()
            with observe_expiry(runtime, events):
                move, row = super().play(*args, **kwargs)
            after = resource.getrusage(resource.RUSAGE_SELF)
            solution = self.strategy._engine.last_solution if row['source'] in ('search','search_checkpoint') else None
            row['performanceDiagnostic'] = dict(
                stopEvents=events,
                selfCpuSeconds=(after.ru_utime+after.ru_stime)-(before.ru_utime+before.ru_stime),
                observerWallSeconds=time.monotonic()-start,
                cpuScope='This process, including its native threads; excludes live Stockfish child.',
                completedPolicyComponentMs=dict(solution.component_ms) if solution else None,
                treeLimit=8192, maxRootSample=32, policyChanged=False)
            return move, row

    return Observed


def contracts():
    from types import SimpleNamespace
    class Expired(RuntimeError): pass
    runtime = SimpleNamespace(BudgetExpired=Expired, CURRENT=SimpleNamespace(phase='search'))
    original = Expired.__init__; events = []
    with observe_expiry(runtime, events):
        try:
            raise Expired('bounded tree capacity')
        except Expired as error:
            assert type(error) is Expired and error.args == ('bounded tree capacity',)
        runtime.CURRENT.phase = 'commit'
        assert str(Expired('commit guard deadline')) == 'commit guard deadline'
    assert Expired.__init__ is original
    assert events == [dict(reason='bounded tree capacity', phase='search'),
                      dict(reason='commit guard deadline', phase='commit')]
    before = list(events)
    Expired('outside observer')
    assert events == before
    try:
        with observe_expiry(runtime, events):
            raise ValueError('unrelated failure')
    except ValueError as error:
        assert str(error) == 'unrelated failure'
    else:
        raise AssertionError('Observer swallowed an unrelated error')
    assert Expired.__init__ is original
    return dict(passed=True, exceptionTypeUnchanged=True, restorationVerified=True,
                unrelatedErrorsPropagate=True)
