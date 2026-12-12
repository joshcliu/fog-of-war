"""Actual controller faults after the cheap required checks have completed."""
from pathlib import Path
import sys
import time
from types import MethodType

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save

path, mode, output = sys.argv[1:]
plan = read(Path(path))
sys.path.insert(0, str(ROOT / plan['work'] / 'source/src'))
import fow_bounded as b
b.ENABLE_QUICK_STANDBY = True
from benchmarks.misty_catastrophe_shortcircuit import policy
Parent = policy.Controller


class Controller(Parent):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        if mode == 'guard':
            def cancelled(obj, move, *a, **kw):
                assert getattr(b.CURRENT, 'fully_checked_decision', None)
                raise b.BudgetExpired('injected optional guard cancellation')
            cancelled.__name__ = '_commit_material_check'
            self.strategy._engine._commit_material_check = MethodType(b.bounded_guard(cancelled), self.strategy._engine)
        elif mode == 'expansion':
            evaluator = self.strategy._engine._stockfish
            original = evaluator.evaluate_children
            def cancelled(*a, **kw):
                if getattr(b.CURRENT, 'fully_checked_decision', None):
                    raise b.BudgetExpired('injected later expansion cancellation')
                return original(*a, **kw)
            evaluator.evaluate_children = cancelled

policy.Controller = Controller
if mode == 'hard':
    original = b.prime_complete_decision
    def prime(solution):
        original(solution)
        if getattr(b.CURRENT, 'fully_checked_decision', None):
            b.CURRENT.deadline = b.CURRENT.search_deadline = time.monotonic() - 1.
    b.prime_complete_decision = prime
elif mode == 'late_commit':
    original = b.commit_stage
    def commit(name, move):
        saved = getattr(b.CURRENT, 'fully_checked_decision', None)
        if saved is not None and not getattr(b.CURRENT, 'priming_decision', False):
            # Simulate a later attempted commit distinct from the saved policy.
            move = next(m for m in b.CURRENT.legal_moves if m != saved['move'])
            b.CURRENT.deadline = b.CURRENT.search_deadline = time.monotonic() - 1.
        return original(name, move)
    b.commit_stage = commit
else:
    assert mode in ('guard', 'expansion')

from benchmarks.compiled_reach.growth_probe import decision
result = decision(plan, 'growth', ROOT / plan['faultCase'])
row = result['turn']; kept = result['checkpoint']
assert kept['fullyCheckedMove'] == row['move'] and kept['fullyCheckedIterations'] >= 1
assert row['kingGuard']['completed'] and row['kingGuard']['output'] == row['move']
assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
assert row['move'] in result['legal']
if mode in ('guard', 'hard', 'late_commit'):
    assert kept['usedCheckedCheckpoint'] and row['commits'][-1][1] == row['move']
if mode == 'guard': assert row['guardIncomplete'] and row['error'] is None
elif mode == 'expansion': assert row['searchInterrupted'] and row['error'] is None
else: assert row['source'] == 'search_checkpoint' and row['error'] == 'whole-turn commit deadline'
save(Path(output), dict(passed=True, mode=mode, result=result))
