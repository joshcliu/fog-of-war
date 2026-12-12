"""Opt-in diagnostic telemetry; no new belief, search or move-selection rule."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


class Capture:
    def __init__(self, controller, folder, turns):
        self.controller = controller
        self.folder = Path(folder)
        self.turns = frozenset(turns)
        self.number = 0
        self.active = False
        self.samples = []
        self.sample_seconds = 0.
        original = controller.enum.sample_root_fens

        def sampled(*args, **kwargs):
            # Call the original sampler exactly once, with its original RNG.
            result = original(*args, **kwargs)
            if self.active:
                start = time.monotonic()
                self.samples.append(dict(caller=sys._getframe(1).f_code.co_name,
                    requested=kwargs['n'], fens=list(result)))
                self.sample_seconds += time.monotonic()-start
            return result

        controller.enum.sample_root_fens = sampled

    def begin(self):
        self.number += 1
        self.active = self.number in self.turns
        self.samples = []
        self.sample_seconds = 0.

    def finish(self, move, row):
        if not self.active or move is None:
            return
        start = time.monotonic()
        controller = self.controller
        enum = controller.enum
        engine = controller.strategy._engine
        decision_hash = digest(row)
        before = (enum.native.stats(), enum.native.scheduling_stats(),
                  enum.native.batch_stats(), enum.digest, engine.rng.getstate())
        enum.validate(enum.snapshot)
        assert row['move'] == move.uci() and row['currentWorlds'] == enum.size
        assert enum.size <= 262144
        # No advance, hypothetical move, RNG draw, or referee input here.
        fens = enum.native.get_by_index(list(range(enum.size)))
        assert len(fens) == enum.size and len(set(fens)) == len(fens)
        assert before == (enum.native.stats(), enum.native.scheduling_stats(),
                          enum.native.batch_stats(), enum.digest, engine.rng.getstate())
        membership = set(fens)
        assert all(f in membership for f in row['roots'])
        assert all(f in membership for sample in self.samples for f in sample['fens'])
        payload = dict(ownTurn=self.number, ply=row['ply'], side=controller.side,
            observation=controller.history.current, chosen=move.uci(),
            decision=row, decisionSha256=decision_hash,
            retainedFens=fens, searchFens=row['roots'], samples=self.samples,
            endpoint=enum.snapshot.__dict__, sampleLoggingSeconds=self.sample_seconds,
            stateUnchanged=True, refereeTruthIncluded=False,
            strengthEvidence=False)
        self.folder.mkdir(parents=True, exist_ok=True)
        target = self.folder/f"turn-{self.number:03d}.json.gz"
        raw = encoded(payload)
        with target.open('xb') as stream:
            with gzip.GzipFile(fileobj=stream, mode='wb', mtime=0, compresslevel=1) as zipped:
                zipped.write(raw)
        file_hash = hashlib.sha256(target.read_bytes()).hexdigest()
        payload_hash = hashlib.sha256(raw).hexdigest()
        elapsed = time.monotonic()-start
        assert elapsed <= 5., 'Diagnostic copy exceeded its separate five-second limit'
        assert digest(row) == decision_hash
        row['supportCapture'] = dict(path=str(target),
            sha256=file_hash, payloadSha256=payload_hash, decisionSha256=decision_hash,
            copySeconds=elapsed, sampleLoggingSeconds=self.sample_seconds,
            ownTurn=self.number, worlds=len(fens), afterMoveChosen=True,
            chargedToGameClock=True, strengthEvidence=False)


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--support-capture', action='store_true')
    parser.add_argument('--capture-turns', default='8,16,24,32,40,48,56,64')
    args, rest = parser.parse_known_args()
    if args.support_capture:
        assert '--catastrophe-shortcircuit' in rest
        metrics = Path(rest[rest.index('--metrics')+1])
        turns = [int(n) for n in args.capture_turns.split(',')]
        assert turns == sorted(set(turns)) and min(turns) >= 1 and max(turns) <= 64
        from benchmarks.misty_catastrophe_shortcircuit import policy
        parent = policy.Controller

        class Controller(parent):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                self.capture = Capture(self, metrics.with_suffix('.support'), turns)

            def play(self, *a, **kw):
                self.capture.begin()
                move, row = super().play(*a, **kw)
                self.capture.finish(move, row)
                return move, row

        policy.Controller = Controller
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter
    sys.argv = [combined_adapter.__file__, *rest]
    combined_adapter.main()


if __name__ == '__main__':
    main()
