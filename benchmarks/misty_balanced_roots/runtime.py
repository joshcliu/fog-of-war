"""Default-off, atomic search-root allocation on the frozen idle-budget parent."""
from contextlib import contextmanager
import hashlib
import random
import time

from benchmarks.misty_balanced_roots.sampling import SamplingExpired, pool_size, select


def terminal_score(board, action, side, evaluator, check):
    import chess
    after = board.copy(stack=False)
    after.push(chess.Move.from_uci(action))
    if after.king(not side) is None:
        return 1.
    king = after.king(side)
    if king is None or after.is_attacked_by(not side, king):
        return -1.
    orthodox = chess.Board(after.fen(en_passant='xfen'))
    if not orthodox.is_valid():
        return 0.  # Explicit surrogate, not an inferred material evaluation.
    # Configured UCI operation cap is 50 ms plus 50 ms protocol slack.
    # Reserve this before issuing a call; do not modify the whole-turn deadline.
    check(.110)
    before = evaluator.fallback_count
    value = evaluator.evaluate(orthodox, side)
    assert evaluator.fallback_count == before, 'Unexpected scoring fallback'
    check()
    return value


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
            # Consume exactly the original uniform draw on the search RNG even
            # if scoring aborts. Later guard/carryover sampling is untouched.
            baseline = original_sample(n=n, rng=rng, **kw)
            if not armed:
                return baseline
            armed = False
            row = dict(enabled=True, applied=False, reason='small or nonstandard sample')
            if report is not None:
                report.append(row)
            if n != 32 or pool_size(enum.size) <= 32:
                return baseline
            turn = runtime.CURRENT
            assert turn is not None and turn.enumerator is enum
            snapshot = enum.snapshot
            enum.validate(snapshot)
            assert snapshot.endpoint == turn.endpoint and snapshot.digest == turn.digest
            legal = tuple(sorted(m.uci() for m in turn.legal_moves))
            if len(legal) < 2:
                row['reason'] = 'single legal action'
                return baseline
            start = time.monotonic()
            # Preserve at least one second for the existing search/commit loop.
            if turn.search_deadline - start < 1.25:
                row['reason'] = 'search reserve'
                return baseline
            deadline = start + .250
            row.update(endpoint=snapshot.endpoint, digest=snapshot.digest,
                       generation=snapshot.generation, retainedWorlds=enum.size)

            def check(reserve=0.):
                runtime.check()
                if time.monotonic() + reserve >= deadline:
                    raise SamplingExpired('proposal deadline')

            try:
                from referee import FowBoard, fow_moves
                material = f'balanced-roots-v1:{seed}:{snapshot.endpoint}:{snapshot.digest}'
                local_rng = random.Random(int.from_bytes(hashlib.sha256(material.encode()).digest(), 'big'))
                pool = original_sample(n=pool_size(enum.size), rng=local_rng)
                boards = {}
                for fen in pool:
                    check()
                    board = FowBoard(fen)
                    assert board.turn == engine.perspective
                    assert sorted(m.uci() for m in fow_moves(board)) == list(legal)
                    boards[fen] = board
                def score(action, fen):
                    return terminal_score(boards[fen], action, engine.perspective, engine._stockfish, check)
                roots, details = select(pool, list(legal), score, local_rng, check)
                enum.validate(snapshot)
                assert tuple(sorted(m.uci() for m in turn.legal_moves)) == legal
                check()
                row.update(details, applied=True, reason='complete equal-size strata')
                return roots
            except SamplingExpired:
                enum.validate(snapshot)
                row['reason'] = 'proposal deadline; original uniform roots retained'
                return baseline
            finally:
                row['seconds'] = time.monotonic()-start

        enum.sample_root_fens = sample
        try:
            return original_choose(*args, **kwargs)
        finally:
            if had_sample:
                enum.sample_root_fens = saved_sample
            else:
                del enum.sample_root_fens

    engine.choose_move = choose
    try:
        yield
    finally:
        if had_choose:
            engine.choose_move = saved_choose
        else:
            del engine.choose_move
