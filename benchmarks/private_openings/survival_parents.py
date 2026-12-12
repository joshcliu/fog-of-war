"""Freeze one private action pair per game, without consulting terminal labels."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import math
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN=ROOT/"benchmarks/plans/local-survival-continuations-2026-11-14-v1.json"


def alternative(r):
    a=r["move"]
    g=r.get("kingGuard") or {}
    if (r["ply"]<8 or r["source"]!="search" or r["error"] is not None or not g.get("completed")
            or (g["endpoint"],g["digest"])!=(r["endpoint"],r["digest"])):
        return None
    counts=g["counts"]
    values=g["values"]
    n=g["worlds"]
    if not n or a not in counts or counts[a][0]!=n or counts[a][1]<=0 or not math.isfinite(values.get(a,float("nan"))):
        return None
    moves=[m for m,(support,risk) in counts.items() if support==n and risk<counts[a][1] and math.isfinite(values.get(m,float("nan")))]
    return min(moves,key=lambda m:(-values[m],counts[m][1],m)) if moves else None


def main():
    plan=read(PLAN)
    archive=ROOT/plan["archive"]
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    roster=read(archive/"protocol.json")
    selected=[]
    for spec in roster["games"]:
        if spec["stage"]!="population":
            continue
        folder=archive/spec["id"]/"game"
        trace=folder/"candidate.jsonl"
        selected_row=None
        # Choose using only the live actor trace. Stop before reading later evaluations.
        for line in trace.open():
            row=json.loads(line)
            move=alternative(row)
            if move:
                selected_row=row
                break
        if not selected_row:
            continue
        # Extract private prefix after choices lock. Neither full board nor opponent moves enter the record.
        ply=row["ply"]
        frames=read(folder/"replay.json")["frames"][:ply+1]
        side=spec["color"]
        assert (ply%2==0)==(side=="white")
        private=dict(side=side,observations=[f[side] for f in frames],
                     ownMoves={str(i):frames[i+1]["move"] for i in range(ply) if (i%2==0)==(side=="white")})
        clock=frames[-1]["clocks"][0 if side=="white" else 1]
        assert abs(clock-row["inputClockSeconds"])<1e-4
        g=row["kingGuard"]
        selected.append(dict(game=spec["id"],seed=spec["seed"],opponent=spec["opponent"],side=side,
                        ply=ply,clock=clock,privateHistory=private, original=row["move"],alternative=move,
                        privateHash=hashlib.sha256(json.dumps(private,sort_keys=True).encode()).hexdigest(),
                        risks=[g["counts"][m] for m in (row["move"],move)],
                        values=[g["values"][m] for m in (row["move"],move)],traceSha=sha(trace)))
    save(out/"parents.json",selected)
    colors=Counter(r["side"] for r in selected)
    # The two seats sharing one seed and opponent form one family for data sufficiency and splits.
    families={(r["opponent"],r["seed"]) for r in selected}
    result=dict(populationGames=48,parents=len(selected),byColor=colors,pairedFamilies=len(families),
                passed=len(families)>=24 and all(colors[s]>=8 for s in ("white","black")),
                protocolSha=sha(PLAN),sourceSha=sha(Path(__file__)),parentsSha=sha(out/"parents.json"))
    save(out/"result.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("outcome-blind private survival continuation cohort"):
        main()
