"""Compare well-valued moves when the incumbent's move may drop a minor piece."""
from collections import Counter
import ctypes
import math
from time import perf_counter
from benchmarks.recapture_reply.policy import costs


class Bound:
    def __init__(self, path):
        self.lib = ctypes.CDLL(str(path))
        self.query = self.lib.exposure_bound
        self.query.argtypes = (ctypes.c_char_p,ctypes.c_char_p)
        self.query.restype = ctypes.c_int

    def get(self, roots, action):
        encoded = action.encode()
        values = [self.query(fen.encode(), encoded) for fen in roots]
        if any(x<0 for x in values):
            raise ValueError("Incompatible private board or illegal action")
        return sum(values)


def select(row, bound, forcing, stop):
    native = row["move"]
    guard = row.get("kingGuard") or {}
    roots = list(dict.fromkeys(row.get("roots") or []))
    snap = row.get("snapshot") or {}
    exact = snap.get("coverage")=="exact" and snap.get("size")==len(roots)
    if (row.get("source") not in ("search","search_checkpoint") or row.get("error") or not roots
            or (len(roots)<8 and not exact) or row["inputClockSeconds"]<15 or not guard.get("completed")
            or (guard.get("digest"),guard.get("endpoint"))!=(row["digest"],row["ply"])):
        return "ineligible", None
    risk = guard["counts"]
    worlds = guard["worlds"]
    values = guard.get("values") or {}
    n = len(roots)
    if not worlds or risk.get(native,[0])[0]!=worlds or not math.isfinite(values.get(native,float("nan"))):
        return "missing native table", None
    upper = bound.get(roots,native)
    if upper < 3*n:
        return "below material threshold", None
    original = costs(roots,native)
    if original["sumPawns"] > upper:
        raise ValueError("Compiled upper bound underestimates the referee calculation")
    if original["sumPawns"] < 3*n:
        return "countercapture available",None
    ranked = sorted((a for a,v in values.items() if a!=native and math.isfinite(v)
                     and v>=values[native]-.20 and a in risk and risk[a][0]==worlds
                     and risk[a][1]<=risk[native][1]),key=lambda a:(-values[a],risk[a][1],a))[:4]
    if not ranked:
        return "no comparable move",None
    wins = Counter()
    for fen in roots:
        if perf_counter() >= stop:
            return "deadline",None
        labels = forcing.get(fen)
        if set(labels)!=set(risk):
            raise ValueError("Incompatible private root menu")
        wins.update(a for a in [native,*ranked] if labels[a]=="W")
    for a in ranked:
        if wins[a] < wins[native]:
            continue
        # The compiled bound can certify that an alternative has no material debt.
        if perf_counter() >= stop:
            return "deadline",None
        direct = bound.get(roots,a)
        cost = costs(roots,a)["sumPawns"] if direct else 0
        if cost > direct:
            raise ValueError("Compiled upper bound below the alternative's material cost")
        if original["sumPawns"]-cost>=2*n:
            if perf_counter() >= stop:
                return "deadline",None
            return "selected",dict(ply=row["ply"], digest=row["digest"], actions=[native,a],worlds=n,
                privateDebt=[original["sumPawns"],cost], value=[values[native],values[a]],
                guards=[risk[native][1],risk[a][1]], forcing=[wins[native],wins[a]], shortlist=ranked)
    return "no qualifying improvement",None
