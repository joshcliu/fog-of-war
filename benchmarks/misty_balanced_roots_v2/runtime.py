"""Same-pool deadline fallback; isolated replacement of the V1 sampling hook."""
from contextlib import contextmanager
import hashlib
import random
import time

from benchmarks.misty_balanced_roots.runtime import terminal_score
from benchmarks.misty_balanced_roots_v2.sampling import SamplingExpired, pool_size, prepare, draw


def stream(seed, snapshot, purpose):
    material = f'balanced-roots-v2:{seed}:{snapshot.endpoint}:{snapshot.digest}:{purpose}'
    return random.Random(int.from_bytes(hashlib.sha256(material.encode()).digest(), 'big'))


@contextmanager
def balanced_roots(runtime, strategy, seed, *, enabled=False, report=None):
    if not enabled:
        yield
        return
    engine = strategy._engine
    original_choose = engine.choose_move
    had_choose, saved_choose = 'choose_move' in vars(engine), vars(engine).get('choose_move')

    def choose(*args, **kwargs):
        enum = engine.enumerator
        original_sample = enum.sample_root_fens
        had_sample, saved_sample = 'sample_root_fens' in vars(enum), vars(enum).get('sample_root_fens')
        armed = True

        def sample(*, n, rng, **kw):
            nonlocal armed
            # Preserve the parent's search-RNG draw count. Small/support-reserve
            # exits retain this sample; once a pool exists, both branches use it.
            original_uniform = original_sample(n=n, rng=rng, **kw)
            if not armed:
                return original_uniform
            armed = False
            row = dict(enabled=True, version=2, applied=False,
                       reason='small or nonstandard sample', fallbackSource='original uniform')
            if report is not None: report.append(row)
            if n != 32 or pool_size(enum.size) <= 32: return original_uniform
            turn = runtime.CURRENT
            assert turn is not None and turn.enumerator is enum
            snapshot = enum.snapshot; enum.validate(snapshot)
            assert snapshot.endpoint == turn.endpoint and snapshot.digest == turn.digest
            legal = tuple(sorted(m.uci() for m in turn.legal_moves))
            if len(legal) < 2:
                row['reason'] = 'single legal action'; return original_uniform
            start = time.monotonic()
            if turn.search_deadline-start < 1.25:
                row['reason'] = 'search reserve'; return original_uniform
            # Pool construction uses one bounded native read (<=256 boards).
            # No content-dependent soft exit returns the independent baseline.
            pool = original_sample(n=pool_size(enum.size), rng=stream(seed, snapshot, 'pool'))
            assert len(pool) == pool_size(enum.size) and len(set(pool)) == len(pool)
            pool_rng = stream(seed, snapshot, 'pilot')
            root_rng = stream(seed, snapshot, 'roots')
            deadline = start+.250
            row.update(endpoint=snapshot.endpoint, digest=snapshot.digest,
                generation=snapshot.generation, retainedWorlds=enum.size,
                poolWorlds=len(pool), poolSha256=hashlib.sha256('\n'.join(pool).encode()).hexdigest(),
                fallbackSource='same proposal pool', branchChosenBeforeRootDraw=True)
            groups, details = None, {}
            def check(reserve=0.):
                runtime.check()
                if time.monotonic()+reserve >= deadline:
                    raise SamplingExpired('proposal deadline')
            try:
                from referee import FowBoard, fow_moves
                boards = {}
                for fen in pool:
                    check(); board = FowBoard(fen)
                    assert board.turn == engine.perspective
                    assert sorted(m.uci() for m in fow_moves(board)) == list(legal)
                    boards[fen] = board
                def score(action, fen):
                    return terminal_score(boards[fen], action, engine.perspective, engine._stockfish, check)
                groups, details = prepare(pool, list(legal), score, pool_rng, check)
                enum.validate(snapshot)
                assert tuple(sorted(m.uci() for m in turn.legal_moves)) == legal
                check()
                row.update(details, applied=True, reason='complete equal-size strata')
            except SamplingExpired:
                groups = None
                enum.validate(snapshot)
                row['reason'] = 'proposal deadline; uniform roots from same pool'
            # Final roots are drawn only after the complete/timeout branch is
            # fixed. No sampler deadline then selects on which roots were drawn.
            selected = draw(pool, groups, root_rng)
            runtime.check()  # Whole-turn failure propagates, never changes pool.
            row['seconds'] = time.monotonic()-start
            return selected

        enum.sample_root_fens = sample
        try:
            return original_choose(*args, **kwargs)
        finally:
            if had_sample: enum.sample_root_fens = saved_sample
            else: del enum.sample_root_fens

    engine.choose_move = choose
    try:
        yield
    finally:
        if had_choose: engine.choose_move = saved_choose
        else: del engine.choose_move
