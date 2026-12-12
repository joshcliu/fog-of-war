"""King-square stratification on a uniform private pool with equal per-world inclusion."""
import hashlib
import random
import time

from private_king_census import king_square


def select_indices(squares, count, offset):
    step, rem = divmod(len(squares), count)
    if rem or step < 1 or not 0 <= offset < step:
        raise ValueError("Invalid equal-mass root stratification")
    order = sorted(range(len(squares)), key=squares.__getitem__)
    return order[offset::step]


def choose(engine, runtime, original, count):
    turn = runtime.CURRENT
    if turn is None or count != 32 or len(original) != count:
        return original
    size = engine.enumerator.size
    if size < 64:
        return original
    start = time.monotonic()
    record = dict(applied=False, reason="reserve", originalCount=count)
    turn.king_balance = record
    if turn.search_deadline - start < .100:
        return original
    endpoint = engine.enumerator.snapshot
    engine.enumerator.validate(endpoint)
    assert endpoint.endpoint == turn.endpoint and endpoint.digest == turn.digest
    key = hashlib.sha256(("fogitos-king-roots-v1\n"+"\n".join(original)).encode()).digest()
    rng = random.Random(key)
    n = min(256,(size//count)*count)
    pool = engine.enumerator.sample_root_fens(n=n,rng=rng)
    king = "k" if engine.perspective else "K"
    squares = [king_square(fen,king) for fen in pool]
    record.update(pool=n, squareCount=len(set(squares)))
    if len(set(squares)) == 1:
        record.update(reason="one king square",seconds=time.monotonic()-start)
        return original
    indices = select_indices(squares,count,rng.randrange(n//count))
    rng.shuffle(indices)
    selected = [pool[i] for i in indices]
    elapsed = time.monotonic()-start
    record.update(seconds=elapsed)
    if elapsed > .012 or time.monotonic() >= turn.search_deadline:
        record.update(reason="sampling deadline")
        return original
    record.update(applied=True,reason="equal-inclusion search roots")
    return selected
