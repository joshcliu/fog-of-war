# V2: capture every private decision, including early-ending games. V1 is preserved.
"""Passive samples from a frozen Mac Misty controller; no model in play."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
FLAGS = dict(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1', FOW_INFORMATION_COST='0')


def prepare(plan):
    if sys.platform != 'darwin':
        raise ValueError('This collection has a separate Mac protocol')
    source, native = ROOT/plan['source'], ROOT/plan['native']
    sys.path[:0] = [str(native), str(source/'src'), str(ROOT/'vendor/mit-starter')]
    import fow_rust.fow_rust as binding
    import fow_chess.cfr.gt_cfr as solver
    import fow_chess.engine_v2 as engine
    paths = [Path(m.__file__).resolve() for m in (binding, solver, engine)]
    assert paths[0].is_relative_to(native.resolve())
    assert all(p.is_relative_to(source.resolve()) for p in paths[1:])
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    assert all(plan['hashes'][p] == h for p, h in hashes.items())
    from benchmarks.misty_resolve_throughout.configuration import configure
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    configure(Path(manifest['stockfish']), enabled=True)
    os.environ.update(FLAGS)
    return hashes


def scheduled(ply, side):
    return 0 <= ply < 128 and ply % 2 == int(not side)


def capture(controller, seed, row):
    start = time.monotonic()
    enum = controller.enum; engine = controller.strategy._engine
    snapshot = enum.snapshot
    enum.validate(snapshot)
    before = engine.rng.getstate(), enum.native.stats(), enum.native.scheduling_stats()
    key = f'private-prior-collection-v1:{seed}:{snapshot.endpoint}:{snapshot.digest}'
    rng = random.Random(int.from_bytes(hashlib.sha256(key.encode()).digest(), 'big'))
    roots = enum.sample_root_fens(n=256, rng=rng)
    enum.validate(snapshot)
    assert before == (engine.rng.getstate(), enum.native.stats(), enum.native.scheduling_stats())
    assert len(roots) == len(set(roots)) == min(256, snapshot.size)
    assert snapshot.endpoint == row['ply'] == row['endpoint'] and snapshot.digest == row['digest']
    assert controller.own.uci() == row['move']
    return dict(roots=roots, snapshot=snapshot.__dict__, seconds=time.monotonic()-start,
                independentRandomness=True, stateUnchanged=True, decisionAlreadyChosen=True)


def controller_class(seed, record=True):
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    class Collector(Parent):
        def play(self, observations, clock, increment, fixed_iterations=None):
            start = time.monotonic()
            assert {k: os.environ.get(k) for k in FLAGS} == FLAGS
            move, row = super().play(observations, clock, increment, fixed_iterations=8)
            if record and scheduled(row['ply'], self.side):
                row['privatePriorSample'] = capture(self, seed, row)
            row['privatePriorCollection'] = dict(fixedIterations=8, enabled=record,
                totalSeconds=time.monotonic()-start, runtimeFlags=dict(FLAGS), modelCalls=0)
            return move, row
    return Collector


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--collection-plan', type=Path, required=True)
    parser.add_argument('--identity-output', type=Path, required=True)
    args, rest = parser.parse_known_args()
    plan = json.loads(args.collection_plan.read_text()); hashes = prepare(plan)
    seed = int(rest[rest.index('--seed')+1])
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_hidden_captor.integration import portable_read
    adapter.Controller = controller_class(seed)
    def setup(stockfish):
        manifest = json.loads((ROOT/plan['manifest']).read_text())
        assert stockfish == Path(manifest['stockfish']).resolve()
        args.identity_output.write_text(json.dumps(dict(hashes=hashes, runtimeFlags=FLAGS,
            fixedIterations=8, learnedModelCalls=0, defaultChanged=False), indent=2)+'\n')
    adapter.configure = setup
    sys.argv = [adapter.__file__, *rest]
    with patch.object(Path, 'read_text', portable_read):
        adapter.main()


if __name__ == '__main__':
    main()
