"""Time-limited alternative search after a one-turn-ahead private trap warning."""
import math
from time import monotonic
from benchmarks.early_trap.policy import actions, measure, IncompatibleRoot


def choose(row, oracle, thresholds, budget=.12):
    start=monotonic()
    native=row["move"]
    def finish(status, move=native, **details):
        elapsed=monotonic()-start
        if elapsed>=budget:
            move,status=native,"deadline"
        return dict(action=move,status=status,seconds=elapsed,**details)
    narrow=actions(row)
    if not narrow or row["inputClockSeconds"]<15:
        return finish("no usable guard")
    roots=list(dict.fromkeys(row["roots"]))
    guard=row["kingGuard"]
    values={a:v for a,v in (guard.get("values") or {}).items() if v is not None and math.isfinite(v)}
    if len(roots)<4 or native not in values:
        return finish("insufficient roots or values")
    n=guard["worlds"]
    def score(a):
        return measure(oracle,roots,a,guard["counts"][a][1]/n)
    try:
        orig=score(native)
        phase=sum(row["ply"]>=p for p in (24,64,120))
        if orig["score"]<=thresholds[str(phase)][0] or not orig["traps"]:
            return finish("below trigger")
        options=sorted(a for a,v in values.items() if a!=native and v>=max(values.values())-.2
                       and guard["counts"].get(a,(0,0))[0]==n)
        eligible=[]
        for a in options:
            if monotonic()-start>=budget:
                return finish("deadline")
            alt=score(a)
            if alt["traps"]<orig["traps"] and alt["score"]<=orig["score"]-1/16:
                eligible.append((alt["score"],-values[a],a,alt))
    except IncompatibleRoot:
        return finish("incompatible")
    if not eligible:return finish("no improvement",offered=len(options))
    if any(a in narrow for _,_,a,_ in eligible):
        return finish("previous shortlist already changes")
    _,_,a,alt=min(eligible,key=lambda z:z[:3])
    return finish("switch",a,offered=len(options),original=orig,alternative=alt,
                  nativeValue=values[native],alternativeValue=values[a])
