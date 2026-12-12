"""Compress a private belief sample to equally weighted tactical representatives."""
import random
import time

import chess


def features(fen, side):
    board = chess.BaseBoard(fen.partition(" ")[0])
    king = board.king(side)
    enemy = board.king(not side)
    if king is None:
        return -1, enemy if enemy is not None else 64
    occupied = board.occupied ^ chess.BB_SQUARES[king]
    nearby = chess.BB_KING_ATTACKS[king] & ~board.occupied_co[side]
    mask = 0
    for square in chess.scan_forward(nearby | chess.BB_SQUARES[king]):
        if board.attackers_mask(not side, square, occupied):
            mask |= chess.BB_SQUARES[square]
    return mask, enemy if enemy is not None else 64


def representatives(keys, n, offset):
    """Equal first-order inclusion probability n/N for every input index."""
    size = len(keys)
    assert 0 < n <= size and 0 <= offset < size
    ordered = sorted(range(size), key=keys.__getitem__)
    return [ordered[(i*size + offset)//n] for i in range(n)]


def sample(enum, n, rng, side, turn):
    now = time.monotonic
    start = now()
    size = enum.size
    count = min(n, size)
    def baseline():
        return enum.sample_root_fens(n=n, rng=rng)
    if turn is None or size <= n:
        if turn is not None:
            turn.root_strata = dict(mode="all", scanned=0)
        return baseline()
    stop = min(start + .150, turn.search_deadline - .150)
    if stop <= start:
        turn.root_strata = dict(mode="reserve", scanned=0)
        return baseline()

    enum.validate(enum.snapshot)
    original = rng.sample(range(size), count)
    local = random.Random(0)
    local.setstate(rng.getstate())
    pool_n = min(size, 8*n)
    chosen = set(original)
    extra = [i for i in local.sample(range(size), pool_n) if i not in chosen][:pool_n-count]
    pool = enum.native.get_by_index(original + extra)
    keys = []
    for i, fen in enumerate(pool):
        if i % 16 == 0 and now() >= stop:
            turn.root_strata = dict(mode="reserve", scanned=i, seconds=now()-start)
            return pool[:count]
        keys.append(features(fen, side))
    indices = representatives(keys, count, local.randrange(len(pool)))
    local.shuffle(indices)
    turn.root_strata = dict(mode="stratified", scanned=len(keys), seconds=now()-start,
                            classes=len(set(keys)), ordinaryClasses=len(set(keys[:count])),
                            selectedClasses=len({keys[i] for i in indices}))
    return [pool[i] for i in indices]
