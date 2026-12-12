"""Equal-inclusion roots stratified by private-world king-danger signatures.

Scoring may determine the partition, but may never inspect the final draw RNG.
Timeout uses the same uniform proposal pool. Both branches give each pool member
inclusion k/M, so adaptive completion does not change marginal root weights.
"""
import time


def partition(pool, signatures, actions, roots=32):
    assert len(pool) == len(signatures) and len(set(pool)) == len(pool)
    assert len(pool) % roots == 0 and len(pool) >= roots
    assert list(actions) == sorted(set(actions))
    assert all(len(row) == len(actions) and set(row) <= {0, 1} for row in signatures)
    n = len(pool)
    counts = [sum(row[j] for row in signatures) for j in range(len(actions))]
    columns = sorted(range(len(actions)), key=lambda j: (-counts[j]*(n-counts[j]), actions[j]))
    order = sorted(range(n), key=lambda i: (tuple(signatures[i][j] for j in columns), pool[i]))
    width = n // roots
    return [order[i:i+width] for i in range(0, n, width)]


def draw(pool, groups, rng, roots=32):
    if groups is None:
        return rng.sample(pool, min(roots, len(pool)))
    assert len(groups) == roots and all(len(g) == len(pool)//roots for g in groups)
    assert sorted(i for group in groups for i in group) == list(range(len(pool)))
    result = [pool[rng.choice(group)] for group in groups]
    rng.shuffle(result)
    return result


def sample(fens, actions, white, proposal_rng, draw_rng, *, seconds=.05,
           scan=None, clock=time.monotonic):
    start = clock()
    n = len(fens)
    assert n and len(set(fens)) == n
    assert list(actions) == sorted(set(actions)) and actions
    assert 0 <= seconds <= .05
    m = n if n < 32 else min(256, n//32*32)
    pool = proposal_rng.sample(range(n), m)
    groups, rows = None, []
    if n > 32:
        if scan is None:
            import chess, fow_rust
            moves = [chess.Move.from_uci(a) for a in actions]
            native_moves = [(a.from_square, a.to_square, a.promotion or 0) for a in moves]
            scan = lambda fen, left: fow_rust.king_risk_counts([fen], native_moves, white, left)
        for i in pool:
            left = start + seconds - clock()
            if left <= 0:
                break
            result = scan(fens[i], min(.05, left))
            if result is None:
                break
            assert len(result) == len(actions) and all(supported == 1 and risk in (0, 1)
                                                       for supported, risk in result)
            rows.append([risk for _, risk in result])
        if len(rows) == m:
            groups = partition(pool, rows, actions)
            if clock() >= start + seconds:
                groups = None
    scored_seconds = clock() - start
    selected = draw(pool, groups, draw_rng)
    assert len(selected) == min(32, n) and len(set(selected)) == len(selected)
    return selected, dict(proposal=pool, groups=groups, completed=groups is not None,
                         scoredWorlds=len(rows), scoringSeconds=scored_seconds,
                         seconds=clock()-start, equalMarginalInclusion=True)
