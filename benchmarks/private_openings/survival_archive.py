"""Apply the frozen private parent collector to the other side of an archived match."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.private_openings.survival_parents import alternative
from benchmarks.submission_composition.study import read, save, sha

PLAN=ROOT/"benchmarks/plans/local-survival-archive-expansion-2026-11-14-v1.json"


def sequence(frames):
    return hashlib.sha256(" ".join(f["move"] for f in frames[1:]).encode()).hexdigest()


def main():
    plan=read(PLAN)
    archive=ROOT/plan["archive"]
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    rows=read(ROOT/plan["prior"])
    old=len(rows)
    seen={sequence(read(p)["frames"]) for p in (ROOT/"results/sketch5-private-openings-2026-11-14-v1").glob("population*/game/replay.json")}
    folders=sorted(archive.glob("confirmation-*/game"))
    assert len(folders)==100
    repeats=0
    for folder in folders:
        trace=folder/"opponent-metrics.jsonl"
        with trace.open() as lines:
            for row in map(json.loads,lines):
                move=alternative(row)
                if move:
                    break
            else:
                continue
        replay=read(folder/"replay.json")
        frames=replay["frames"]
        fingerprint=sequence(frames)
        if fingerprint in seen:
            repeats+=1
            continue
        seen.add(fingerprint)
        ply=row["ply"]
        side="white" if ply%2==0 else "black"
        assert replay[side]=="Frozen Fogitos v5"
        prefix=frames[:ply+1]
        private=dict(side=side,observations=[f[side] for f in prefix],
                     ownMoves={str(i):prefix[i+1]["move"] for i in range(ply) if (i%2==0)==(side=="white")})
        inputs=[e["text"] for e in replay["protocol"]["events"] if e["side"]==side and e["direction"]=="input"
                and e["ply"]<=ply and len(e["text"])==64]
        assert inputs==private["observations"]
        clock=prefix[-1]["clocks"][0 if side=="white" else 1]
        assert abs(row["inputClockSeconds"]-clock)<1e-4
        spec=read(folder/"spec.json")
        a=row["move"]
        g=row["kingGuard"]
        rows.append(dict(game=replay["id"],seed=spec["seed"],opponent="streaming-recovery",side=side,ply=ply,clock=clock,
                         original=a,alternative=move,privateHistory=private,privateHash=hashlib.sha256(json.dumps(private,sort_keys=True).encode()).hexdigest(),
                         risks=[g["counts"][m] for m in (a,move)],values=[g["values"][m] for m in (a,move)],
                         replaySha=sha(folder/"replay.json"),traceSha=sha(trace)))
    colors=Counter(r["side"] for r in rows)
    families={(r["opponent"],r["seed"]) for r in rows}
    result=dict(original=old,added=len(rows)-old,allParents=len(rows),pairedFamilies=len(families),colors=colors,
                byOpponent=Counter(r["opponent"] for r in rows), excludedDuplicateEligible=repeats,
                passed=len(families)>=24 and min(colors.values())>=8,planSha=sha(PLAN),priorSha=sha(ROOT/plan["prior"]),
                collectorSha=sha(ROOT/"benchmarks/private_openings/survival_parents.py"),sourceSha=sha(Path(__file__)))
    save(out/"parents.json",rows)
    result["parentsSha"]=sha(out/"parents.json")
    save(out/"result.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("inventory frozen release decisions in archived independent opponents"):
        main()
