"""Locked preflight checks for the opt-in deadline hook; no strength games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import signal
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from benchmarks.misty_belief_rules_audit.locate import completed_absent, read, save


def checks(passed):
    from benchmarks.misty_idle_budget import policy, adapter

    class Native:
        def __init__(self):
            self.worlds = 0
            self.done = False
        def size(self): return self.worlds
        def finished(self): return self.done
        def stats(self): return (0, self.worlds, 0, self.done, False, 0, 0, 0)

    def fixture(name, initial, rescue_end, changes, expected_extra, expected_worlds, expected_done):
        clock, calls = [0.], []
        enum = object.__new__(policy.IdleBudgetEnumerator)
        enum.native = Native()
        enum.rescue_end = rescue_end
        def advance(self, end):
            calls.append(end)
            clock[0] = end
            worlds, done = initial if len(calls) == 1 else changes[min(len(calls)-2, len(changes)-1)]
            self.native.worlds, self.native.done = worlds, done
            self.snapshot = (worlds, done, len(calls))
            return [dict(call=len(calls))]
        with patch.object(policy.time, 'monotonic', lambda:clock[0]), patch.object(policy.ParentEnumerator, 'advance', advance):
            slices = enum.advance(1.)
        assert len(calls)-1 == expected_extra and len(slices) == len(calls)
        assert enum.size == expected_worlds and enum.native.finished() == expected_done
        assert enum.snapshot == (expected_worlds, expected_done, len(calls))
        assert enum.idle_report['extraSlices'] == expected_extra
        assert enum.idle_report['recovered'] == (initial[0] == 0 and expected_worlds > 0)
        if expected_extra:
            assert all(e <= rescue_end for e in calls[1:])
        passed.append(name)

    fixture('healthy-support-keeps-ordinary-work', (7, False), 2., [], 0, 7, False)
    fixture('finished-empty-does-not-loop', (0, True), 2., [], 0, 0, True)
    fixture('no-reserve-headroom-does-not-loop', (0, False), .8, [], 0, 0, False)
    fixture('first-current-output-stops-extension', (0, False), 2., [(0,False),(3,False)], 2, 3, False)
    fixture('deadline-stops-unfinished-extension', (0, False), 1.011, [(0,False)], 3, 0, False)
    fixture('finished-empty-stops-extension', (0, False), 2., [(0,True)], 1, 0, True)

    enum = object.__new__(policy.IdleBudgetEnumerator)
    with patch.object(policy.ParentEnumerator, 'advance', side_effect=ValueError('fixture')):
        try: enum.advance(1.)
        except ValueError as error: assert str(error) == 'fixture'
        else: raise AssertionError('Unexpected error suppressed')
    passed.append('unexpected-enumeration-error-propagates')

    controller = object.__new__(policy.Controller)
    controller.enum = SimpleNamespace(rescue_end=None, idle_report=None)
    runtime = SimpleNamespace(budget=lambda clock, increment:5.)
    def play(self, observations, clock, increment, fixed_iterations=None):
        assert self.enum.rescue_end == 103.85
        assert fixed_iterations == 17
        self.enum.idle_report = {'fixture':True}
        return 'move', {'parent':True}
    with patch.dict(sys.modules, {'fow_bounded':runtime}), patch.object(policy.time, 'monotonic', lambda:100.), patch.object(policy.ParentController, 'play', play):
        move, row = controller.play([],180.,2.,17)
    assert move == 'move' and row == {'parent':True,'idleBeliefBudget':{'fixture':True}}
    assert controller.enum.rescue_end is None
    passed.append('controller-keeps-search-and-commit-reserves')
    with patch.dict(sys.modules, {'fow_bounded':runtime}), patch.object(policy.ParentController, 'play', side_effect=RuntimeError('fixture')):
        try: controller.play([],180.,2.)
        except RuntimeError: pass
        else: raise AssertionError('Unexpected controller error suppressed')
    assert controller.enum.rescue_end is None
    passed.append('exception-clears-temporary-deadline')

    class Delegated(Exception): pass
    captured = []
    def execute(path, argv):
        captured.append((path,argv))
        raise Delegated
    flags = ['--resolve-throughout','--bounded','--seed','17']
    with patch.object(sys, 'argv', [adapter.__file__, *flags]), patch.object(adapter.os, 'execv', execute):
        try: adapter.main()
        except Delegated: pass
        else: raise AssertionError('Default did not delegate')
    assert len(captured) == 1 and captured[0][1][2:] == flags
    assert captured[0][1][1] == str(ROOT/'benchmarks/misty_resolve_throughout/adapter.py')
    passed.append('flag-off-executes-unchanged-parent')

    # Real frozen native path on two controlled one-ply fixtures. These are
    # semantic integration checks, not a substitute for matched search parity.
    import chess
    from referee import FowBoard, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    before = FowBoard()
    after = before.copy(stack=False)
    after.push_uci('e2e4')
    for correct in (True, False):
        history = PrivateHistory(chess.WHITE)
        history.accept(observation(before,chess.WHITE))
        obs = history.accept(observation(after,chess.WHITE))
        enum = policy.IdleBudgetEnumerator(chess.WHITE, 1650001)
        enum.update_own_move(chess.Move.from_uci('e2e4' if correct else 'e2e3'), obs)
        start = time.monotonic()
        enum.rescue_end = start+2.
        enum.advance(start+1.)
        assert enum.native.finished() and enum.size == (1 if correct else 0)
        assert enum.idle_report['extraSlices'] == 0
        enum.validate(enum.snapshot)
        passed.append('native-own-move-valid' if correct else 'native-contradiction-finished-empty')
    assert len(passed) == 12
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    assert sys.platform == 'linux' and plan['status'] == 'registered'
    out = ROOT/plan['output']
    assert out.resolve().is_relative_to(ROOT/'results') and not out.exists()
    with compute_slot(plan['id']):
        verify_files(plan)
        completed_absent(plan['afterJob'])
        assert read(ROOT/plan['probeSummary'])['mechanismGatePassed']
        manifest = read(ROOT/plan['manifest'])
        identity = read(ROOT/plan['frozenIdentity'])
        verify_files(manifest)
        verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
        assert Path(sys.executable).resolve() == Path(manifest['python']).resolve()
        sys.path[:0] = [manifest['source']+'/src',str(ROOT/'vendor/mit-starter')]
        out.mkdir(parents=True,exist_ok=False)
        result = dict(passed=False,createdAt=datetime.now(timezone.utc).isoformat(),
                      strengthGames=0,stockfishLaunched=False,checks=[])
        def timeout(signum, frame):
            raise TimeoutError('Registered preflight runtime exhausted')
        previous_handler = signal.signal(signal.SIGALRM, timeout)
        signal.alarm(plan['resources']['maximumRuntimeSeconds'])
        try:
            checks(result['checks'])
            verify_files(plan)
            verify_files(manifest)
            verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            result.update(passed=True, limitations=[
                'Flag-off execution target and arguments are tested; complete matched solver/runtime parity is still pending.',
                'Deadline controls include deterministic fixtures and two real native one-ply fixtures, not full-game timing or strength.',
                'No automatic game stage, original100 continuation, upload or default change.'])
        except BaseException as error:
            result['error'] = repr(error)
            raise
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous_handler)
            result['completedAt'] = datetime.now(timezone.utc).isoformat()
            save(out/'summary.json',result)


if __name__ == '__main__': main()
