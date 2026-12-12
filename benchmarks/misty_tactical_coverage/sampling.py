"""Isolated equal-mass tactical strata; no bot imports this experiment yet."""
import random
import time


class PreparationExpired(Exception):
    pass


def feature(board, side):
    """Grouping cues, not probabilities or assertions that a move is safe.

    Pre-move attacks miss some discovered attacks. That is intentional: no
    successor enumeration or Stockfish calls occur in the proposal scan.
    """
    import chess
    king = board.king(side)
    if king is None:
        raise ValueError('Private root has no own king')
    ring = chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king]
    danger = sum(chess.BB_SQUARES[s] for s in chess.scan_forward(ring)
                 if board.is_attacked_by(not side, s))
    pieces = board.occupied_co[side] & ~board.pawns & ~board.kings
    exposed = sum(chess.BB_SQUARES[s] for s in chess.scan_forward(pieces)
                  if board.is_attacked_by(not side, s))
    near_promotion = (chess.BB_RANK_2 | chess.BB_RANK_3 if side else
                      chess.BB_RANK_6 | chess.BB_RANK_7)
    pawns = board.pawns & board.occupied_co[not side] & near_promotion
    enemy_king = board.king(not side)
    return danger, exposed, pawns, -1 if enemy_king is None else enemy_king


def groups_for(pool, signatures, count, tie_rng):
    if len(pool) % count or len(pool) != len(signatures):
        raise ValueError('Equal-size partition required')
    indices = list(range(len(pool)))
    tie_rng.shuffle(indices)
    indices.sort(key=lambda i: signatures[i])
    width = len(pool)//count
    return [[pool[i] for i in indices[j:j+width]] for j in range(0,len(pool),width)]


def draw(pool, groups, count, root_rng):
    if groups is None:
        return root_rng.sample(pool, count)
    if len(groups) != count or len({len(g) for g in groups}) != 1:
        raise ValueError('Unequal masses cannot use equal root weights')
    if sorted(x for g in groups for x in g) != sorted(pool):
        raise ValueError('Partition does not cover the pool exactly')
    return [root_rng.choice(g) for g in groups]


def sample(fens, side, seed, count=128, pool_cap=1024, seconds=.15,
           clock=time.monotonic, feature_function=feature):
    """Same-pool fallback fixes the completion-dependent selection bias.

    For N>=count, a uniform M-board pool is partitioned into count groups of
    exactly M/count boards. One independent draw per group gives every pool
    member conditional inclusion count/M. A timeout's same-pool uniform draw
    has the same probability. Thus global marginal inclusion is count/N even
    when preparation completion depends on the sampled pool. This is not a
    claim of unbiased nonlinear CFR policies or calibrated opponent likelihood.
    """
    import chess
    if count < 1 or pool_cap < count or seconds < 0:
        raise ValueError('Invalid sampling bounds')
    if not fens or len(set(fens)) != len(fens):
        raise ValueError('Distinct nonempty retained support required')
    start = clock()
    n = len(fens); count = min(count,n)
    if n <= count:
        return list(fens), dict(branch='census',pool=n,roots=n,seconds=clock()-start,
                                equalInclusion=True,featureCalls=0)
    size = count * (min(n,pool_cap)//count)
    pool = random.Random(f'{seed}:pool').sample(list(fens),size)
    groups = None; calls = 0; branch = 'same-pool-uniform'
    if size > count:
        signatures = []
        try:
            for fen in pool:
                if clock()-start >= seconds:
                    raise PreparationExpired()
                signatures.append(feature_function(chess.Board(fen),side));calls += 1
            groups = groups_for(pool,signatures,count,random.Random(f'{seed}:partition'))
            if clock()-start >= seconds:
                raise PreparationExpired()
            branch = 'stratified'
        except PreparationExpired:
            groups = None
    # Branch chosen before independent root RNG draws; never reject after
    # seeing the selected roots. Full-turn timeout remains the caller's concern.
    roots = draw(pool,groups,count,random.Random(f'{seed}:roots'))
    return roots, dict(branch=branch,pool=size,roots=count,seconds=clock()-start,
                       equalInclusion=True,featureCalls=calls,
                       groupSize=size//count if groups is not None else None)
