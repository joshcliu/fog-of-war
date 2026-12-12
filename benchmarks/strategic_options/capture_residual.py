"""Read-only post-commit sample from the original v5 ledger."""
from hashlib import sha256
from math import isfinite
import random
from time import monotonic


def capture(ledger, row, final):
    if not (16 <= row["ply"] <= 95 and row["currentWorlds"] >= 128 and len(row["roots"]) == 32):
        return None
    if len(set(row["roots"])) != 32:
        return None
    guard = row.get("kingGuard") or {}
    if row["source"] not in ("search", "search_checkpoint") or row.get("error") or not guard.get("completed"):
        return None
    if (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"]):
        return None
    counts = guard["counts"]
    native = row["move"]
    n = guard["worlds"]
    if n < 1 or counts.get(native, [0])[0] != n:
        return None
    alternatives = []
    for action, (seen, risk) in counts.items():
        score = guard["values"].get(action)
        if action != native and seen == n and risk <= counts[native][1] and isinstance(score, (float, int)) and isfinite(score):
            alternatives.append((-score, action))
    if not alternatives:
        return None
    began = monotonic()
    if final - began <= .050:
        return dict(reason="no headroom", headroom=final-began)
    snapshot = ledger.snapshot
    if snapshot is None or snapshot.endpoint != row["endpoint"] or snapshot.digest != row["digest"]:
        raise ValueError("Current observation and root sample disagree")
    rng = random.Random(sha256(("residual-clock-v1/" + row["digest"]).encode()).digest())
    sample = ledger.sample_root_fens(n=128, rng=rng)
    ledger.validate(snapshot)
    seen = set(row["roots"])
    extra = []
    for fen in sample:
        if fen not in seen:
            extra.append(fen)
            seen.add(fen)
            if len(extra) == 96:
                break
    if len(extra) != 96:
        return dict(reason="short distinct sample", available=len(extra))
    finished = monotonic()
    return dict(reason="sampled", native=native, alternative=min(alternatives)[1], extra=extra, headroom=final-finished,
                sampleSeconds=finished-began, generation=snapshot.generation, endpoint=snapshot.endpoint, digest=snapshot.digest)

