"""Private symbolic standby for a frozen-v5 controller. The solver still owns searched turns."""
import ctypes as ct
from pathlib import Path
import random
import time

from benchmarks.misty_resilience import emergency

Masks = ct.c_uint64 * 7


class Tracker:
    def __init__(self, white, binary):
        self.white = white
        self.lib = ct.CDLL(str(Path(binary).resolve()))
        ptr, s, i, mask = ct.c_void_p, ct.c_char_p, ct.c_int, ct.POINTER(ct.c_uint64)
        for name, result, inputs in (("sh_new",ptr,[i]),("sh_delete",None,[ptr]),
              ("sh_step",i,[ptr,s,s,s]),("sh_masks",None,[ptr,mask]),
              ("sh_threat",i,[mask,s,i,s]),("sh_view",None,[s,i,mask])):
            f = getattr(self.lib,name)
            f.restype, f.argtypes = result, inputs
        self.handle = self.lib.sh_new(white)
        if not self.handle: raise RuntimeError("unable to initialize private domains")
        self.view = None
        self.ply = -1
        self.error = None

    def close(self):
        if self.handle:
            self.lib.sh_delete(self.handle)
            self.handle = None

    def observe(self, view, own=None):
        current = view.encode()
        if self.view is not None and not self.error:
            if not self.lib.sh_step(self.handle,self.view,current,own.encode() if own else None):
                self.error = f"no surviving symbolic transition at ply {self.ply+1}"
        self.view = current
        self.ply += 1

    def certified(self, history, legal, mode, deadline):
        if self.view != history.current.encode() or self.ply != history.ply:
            raise ValueError("symbolic tracker is on a different private turn")
        if mode == "plain" or self.error:
            return []
        masks = Masks()
        if mode == "history":
            self.lib.sh_masks(self.handle,masks)
        elif mode == "sight":
            self.lib.sh_view(self.view,self.white,masks)
        else:
            raise ValueError(mode)
        safe = []
        for m in legal:
            if time.monotonic() >= deadline:break
            verdict = self.lib.sh_threat(masks,self.view,self.white,m.uci().encode())
            if verdict == 0:safe.append(m)
            elif verdict not in (1,2):raise ValueError("invalid safety verdict")
        return safe


def prepare(tracker, mode, history, legal, recent, seed, end):
    ordered = sorted(legal,key=lambda m:m.uci())
    rng = random.Random(f"fogitos-standby/{seed}/{int(history.side)}/{history.ply}")
    blind = rng.choice(ordered)
    # This draw and the one choosing among ties reproduce the plain standby.
    safe = tracker.certified(history,ordered,mode,end)
    chosen, report = emergency.choose(history,ordered,recent,end=end)
    if report["reason"] == "visible royal capture":
        return chosen, dict(mode=mode,reason="royal capture",certified=len(safe),changed=False,error=tracker.error)
    if report["completed"]:
        ranks = {r["move"]:r["rank"] for r in report["scores"]}
        def best(moves):
            value=max(ranks[m.uci()] for m in moves)
            return rng.choice([m for m in moves if ranks[m.uci()]==value])
        plain = best(ordered)
        selected = best(safe) if safe and plain not in safe else plain
        why = "tactical rank"
    else:
        plain = blind
        selected = rng.choice(safe) if safe and plain not in safe else plain
        why = "deadline"
    return selected,dict(mode=mode,reason=why,certified=len(safe),plain=plain.uci(),
                         checkedSafe=selected in safe,changed=selected!=plain,error=tracker.error)
