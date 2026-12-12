"""Rank a native move and conservative alternatives using private sampled roots."""
import ctypes
import math


class IncompatibleRoot(ValueError):
    pass


class TrapOracle:
    def __init__(self, path):
        self.lib = ctypes.CDLL(str(path))
        self.run = self.lib.trap_counts
        self.run.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int))
        self.run.restype = ctypes.c_int

    def counts(self, fen, action):
        out = (ctypes.c_int * 4)()
        rc = self.run(fen.encode(), action.encode(), out)
        if rc == -1:
            raise IncompatibleRoot(action)
        if rc:
            raise ValueError(f"Private-root move mismatch ({rc}): {action}, {fen}")
        return list(out)


def actions(row):
    g = row.get("kingGuard") or {}
    native = row["move"]
    if (row.get("source") not in ("search", "search_checkpoint") or row.get("error")
            or not g.get("completed") or (row["endpoint"],row["digest"])!=(g["endpoint"],g["digest"])
            or not row.get("roots") or not g.get("worlds")):
        return []
    n = g["worlds"]
    seen, losses = g["counts"].get(native,(0,0))
    if seen != n:
        return []
    values = {m:v for m,v in (g.get("values") or {}).items() if v is not None and math.isfinite(v)}
    if native not in values:
        return [native]
    alts = [m for m,v in values.items() if m != native and v >= max(values.values())-.2
            and g["counts"].get(m, (0,n))[0]==n and g["counts"][m][1]<=losses]
    return [native,*sorted(alts,key=lambda m:(-values[m],g["counts"][m][1],m))[:3]]


def measure(oracle, roots, move, immediate):
    immediate_worlds = traps = tight = 0
    for fen in roots:
        hit, _, zero, one = oracle.counts(fen, move)
        immediate_worlds += hit
        traps += bool(zero)
        tight += bool(one and not zero)
    surviving = len(roots)-immediate_worlds
    latent = traps / max(1,surviving)
    return dict(score=immediate+(1-immediate)*latent, latent=latent, traps=traps, tight=tight,
                exposed=immediate_worlds, worlds=len(roots), immediate=immediate)


def decide(row, oracle):
    menu = actions(row)
    if not menu:
        return dict(actions={},candidate=row["move"],status="unavailable")
    g = row["kingGuard"]
    roots = list(dict.fromkeys(row["roots"]))
    try:
        scores = {m:measure(oracle,roots,m,g["counts"][m][1]/g["worlds"]) for m in menu}
    except IncompatibleRoot:
        return dict(actions={},candidate=row["move"],status="incompatible root")
    native = menu[0]
    selected = native
    if scores[native]["traps"]:
        alternatives = [m for m in menu[1:] if scores[m]["traps"] < scores[native]["traps"]
                    and scores[m]["score"] <= scores[native]["score"]-1/16]
        if alternatives:
            selected = min(alternatives,key=lambda m:(scores[m]["score"],-g["values"][m],m))
    return dict(actions=scores,candidate=selected,status="measured")
