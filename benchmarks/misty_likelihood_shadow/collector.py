"""Read-only samples after a fixed-work decision; no likelihood enters play."""
import argparse
import hashlib
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def capture(controller, seed, row):
    start = time.monotonic()
    snapshot = controller.enum.snapshot
    controller.enum.validate(snapshot)
    engine = controller.strategy._engine
    before = engine.rng.getstate()
    key = f'{seed}:{snapshot.endpoint}:{snapshot.digest}:shadow-only'
    rng = random.Random(int.from_bytes(hashlib.sha256(key.encode()).digest(), 'big'))
    roots = controller.enum.sample_root_fens(n=256, rng=rng)
    controller.enum.validate(snapshot)
    assert engine.rng.getstate() == before
    assert len(roots) == len(set(roots)) == min(256, snapshot.size)
    assert snapshot.endpoint == row['endpoint'] and snapshot.digest == row['digest']
    return dict(roots=roots, snapshot=snapshot.__dict__, independentRandomness=True,
                seconds=time.monotonic()-start, decisionAlreadyChosen=True)


def controller_class(idle, seed, record=True):
    from benchmarks.misty_deadline_contract.adapter import Controller as Opening
    from benchmarks.misty_idle_budget.policy import Controller as Idle
    parent = Idle if idle else Opening

    class Collector(parent):
        def play(self, observations, clock, increment, fixed_iterations=None):
            move, row = super().play(observations, clock, increment, fixed_iterations=8)
            ply = row['ply']
            if record and 8 <= ply <= 57 and (ply - int(not self.side)) % 8 == 0:
                row['likelihoodShadow'] = capture(self, seed, row)
            return move, row
    return Collector


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--diagnostic-kind', choices=['idle', 'opening'], required=True)
    p.add_argument('--shadow-record', action='store_true')
    args, rest = p.parse_known_args()
    seed = int(rest[rest.index('--seed')+1])
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    adapter.Controller = controller_class(args.diagnostic_kind == 'idle', seed, args.shadow_record)
    adapter.configure = lambda sf: configure(sf, enabled=args.diagnostic_kind == 'idle')
    sys.argv = [adapter.__file__, *rest]
    with patch.object(Path, 'read_text', portable_read):
        adapter.main()


if __name__ == '__main__':
    main()
