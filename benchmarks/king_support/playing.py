"""Broader proposals for v5, paired with their probability mass in the solver."""
from collections import Counter
from hashlib import sha256
import os
import random
import time

from benchmarks.king_support.proposal import select

ENABLED = os.environ.get("FOGITOS_KING_SUPPORT_DISABLED") != "1"


def choose(engine, turn, original, posterior):
    # The ordinary draw has already consumed exactly the parent RNG sequence.
    if not ENABLED or not posterior or turn is None:
        return original
    posterior.support_weights = None
    if (len(original) != 32 or engine.enumerator.size <= 32 or posterior.exhausted
            or posterior.reader.tracker.enemy in posterior.reader.seen.view):
        return original
    record = {"used": False, "reason": "reserve", "pool": 0, "locations": 0}
    turn.king_support = record
    start = time.monotonic()
    if turn.search_deadline - start < .100:
        return original
    snapshot = engine.enumerator.snapshot
    engine.enumerator.validate(snapshot)
    assert (snapshot.endpoint, snapshot.digest) == (turn.endpoint, turn.digest)
    rng = random.Random(sha256(("\n".join(original) + "\nking-support-rc1").encode()).digest())
    pool = engine.enumerator.sample_root_fens(n=min(1000, engine.enumerator.size), rng=rng)
    selected, weights, counts = select(pool, posterior.reader, posterior.model, 32, rng)
    end = time.monotonic()
    record.update(pool=len(pool), locations=len(counts), seconds=end-start)
    if len(counts) == 1:
        record["reason"] = "one location"
    elif end - start > .040 or end >= turn.search_deadline:
        record["reason"] = "deadline"
    else:
        enemy = "k" if posterior.white else "K"
        from benchmarks.private_danger.histogram import king_square
        squares = [king_square(f, enemy) for f in selected]
        per_square = {}
        for s, w in zip(squares, weights, strict=True):
            assert s not in per_square or per_square[s] == w
            per_square[s] = w
        posterior.support_weights = (Counter(squares), per_square)
        record.update(used=True, reason="broad posterior", represented=len(per_square),
                      originalLocations=len({king_square(f, enemy) for f in original}))
        return selected
    return original


def for_boards(instrument, boards, white, weights_type):
    counts, per_square = instrument.support_weights
    squares = [b.king(not white) for b in boards]
    assert white == instrument.white and Counter(squares) == counts
    instrument.stats["solves"] += 1
    instrument.stats["ambiguous"] += 1
    return weights_type([per_square[s] for s in squares], instrument.stats)
