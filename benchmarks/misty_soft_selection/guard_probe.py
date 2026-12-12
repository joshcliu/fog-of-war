"""Controlled cancellation faults against the exact frozen runtime, on Sketch5."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tree_refinement.configuration import configure


@dataclass(frozen=True)
class Move:
    text: str

    def uci(self):
        return self.text


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    a = p.parse_args()
    m = json.loads(a.manifest.read_text())
    configure(m['stockfish'], m['source'], enabled=True, resolve_throughout=True)
    import fow_bounded as runtime
    runtime.ENABLE_DEADLINE_CONTRACT = True
    first, second = Move('a2a3'), Move('b2b3')
    snap = SimpleNamespace(endpoint=7, digest='private-fixture')

    def validate(value):
        assert value is snap, 'Changed snapshot'

    enum = SimpleNamespace(snapshot=snap, validate=validate)
    engine = SimpleNamespace(rng=random.Random(1490001))
    checks = []
    with runtime.Turn(time.monotonic()+60, time.monotonic()+50, 7, snap.digest) as turn:
        turn.phase = 'commit'
        turn.enumerator = enum
        turn.legal_moves = (first, second)

        @runtime.bounded_guard
        def completed(engine, move):
            engine.rng.random()
            return second

        before = engine.rng.getstate()
        assert completed(engine, first) == second
        assert engine.rng.getstate() != before
        saved = turn.completed_move
        assert saved.move == second and turn.guards[-1]['completed']
        checks.append('Completed guard publishes move and advances RNG')

        @runtime.bounded_guard
        def interrupted_inside(engine, move):
            engine.rng.random()
            raise runtime.BudgetExpired('controlled mid-guard cancellation')

        before = engine.rng.getstate()
        assert interrupted_inside(engine, second) == second
        assert engine.rng.getstate() == before and turn.completed_move is saved
        assert not turn.guards[-1]['completed']
        checks.append('Mid-guard expiry retains input, RNG, and previous checkpoint')

        @runtime.bounded_guard
        def interrupted_after(engine, move):
            engine.rng.random()
            return first

        with patch.object(runtime, 'guard_check', side_effect=[None, runtime.BudgetExpired('post-check expiry')]):
            assert interrupted_after(engine, second) == second
        assert engine.rng.getstate() == before and turn.completed_move is saved
        assert not turn.guards[-1]['completed']
        checks.append('Expiry after proposed result discards result and restores RNG')

        @runtime.bounded_guard
        def unexpected_error(engine, move):
            raise ValueError('controlled non-deadline fault')

        try:
            unexpected_error(engine, second)
        except ValueError:
            pass
        else:
            raise AssertionError('Non-deadline error was swallowed')
        assert turn.completed_move is saved and not turn.guard_active
        checks.append('Unexpected errors propagate without publishing a move')
        assert runtime.retained_move() == second
        checks.append('Retained move belongs to current private snapshot')
    print(json.dumps(dict(passed=True, checks=checks, strengthEvidence=False)))


if __name__ == '__main__':
    main()
