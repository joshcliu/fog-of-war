"""Read-only private belief telemetry after a frozen controller's decision.

The sampler owns a separate RNG. It never receives referee state, outcomes or
opponent moves. Its time (including serialization/write) is charged on the wire.
"""
import hashlib
import json
import math
import random
import time


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False).encode()).hexdigest()


def capture(controller, row, inputs, seed, count):
    enum = controller.enum
    engine = controller.strategy._engine
    before = (engine.rng.getstate(), enum.native.stats(), enum.native.scheduling_stats(),
              enum.snapshot, enum.digest, len(enum.events), controller.own)
    snapshot = enum.snapshot
    current = (snapshot is not None and snapshot.endpoint == controller.history.ply
               and snapshot.endpoint == len(enum.events) and snapshot.digest == enum.digest)
    population = enum.size if current else 0
    # A sample describes this retained set, not the exact posterior or its truth.
    sampling_key = dict(namespace='fogitos-belief-telemetry-v1', seed=seed,
                        side=bool(controller.side), digest=enum.digest)
    independent = random.Random(int(digest(sampling_key), 16))
    indices = independent.sample(range(population), min(count, population))
    boards = list(enum.native.get_by_index(indices)) if indices else []
    solution = engine.last_solution
    raw = None
    if row['source'] in ('search', 'search_checkpoint') and solution is not None:
        assert solution.iterations == row['iterations']
        raw = dict(policy={move.uci(): float(p) for move, p in solution.strategy_at_root.items()},
                   value=float(solution.value_at_root), iterations=solution.iterations)
        assert all(math.isfinite(p) and p >= 0 for p in raw['policy'].values())
        assert math.isfinite(raw['value']) and -1.000001 <= raw['value'] <= 1.000001
        assert abs(sum(raw['policy'].values())-1) < 1e-8
    after = (engine.rng.getstate(), enum.native.stats(), enum.native.scheduling_stats(),
             enum.snapshot, enum.digest, len(enum.events), controller.own)
    assert before == after, 'Logging mutated frozen search, RNG, belief or own action'
    return dict(version=1, side='white' if controller.side else 'black', seed=seed,
                ply=controller.history.ply, privateInputs=list(inputs),
                observation=controller.history.current,
                legal=sorted(m.uci() for m in controller.history.legal_moves()),
                selected=row['move'], source=row['source'], snapshot=row['snapshot'],
                currentEndpoint=current, population=population, indices=indices, boards=boards,
                samplingKey=sampling_key, enumerationComplete=enum.native.finished(),
                rawSearch=raw, searchedBoards=list(row.get('roots') or []),
                rngSha256=digest(engine.rng.getstate()), stateUnchanged=True)


def install(module, path, seed, count=256):
    constructor = module.Controller
    handle = path.open('x')

    def logged_controller(*args, **kwargs):
        # The frozen release constructor can be functools.partial, and its
        # catastrophe repair binds play on the instance after construction.
        controller = constructor(*args, **kwargs)
        original_play, original_close = controller.play, controller.close

        def play(observations, clock, increment, fixed_iterations=None):
            started = time.monotonic()
            move, row = original_play(observations, clock, increment, fixed_iterations)
            if move is None:
                return move, row
            began = time.monotonic()
            private = capture(controller, row, observations, seed, count)
            private['captureSeconds'] = time.monotonic()-began
            encoded = json.dumps(private, separators=(',', ':'), allow_nan=False)
            handle.write(encoded+'\n'); handle.flush()
            row['beliefLogging'] = dict(version=1, bytes=len(encoded)+1,
                seconds=time.monotonic()-began, privateSha256=hashlib.sha256(encoded.encode()).hexdigest(),
                sampleSize=len(private['boards']), stateUnchanged=True)
            row['includingLoggingSeconds'] = time.monotonic()-started
            return move, row

        def close():
            try:
                return original_close()
            finally:
                handle.close()

        controller.play, controller.close = play, close
        return controller

    module.Controller = logged_controller

