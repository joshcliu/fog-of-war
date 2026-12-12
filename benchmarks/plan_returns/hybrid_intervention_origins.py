"""Extract exact referee stems and separate player histories for on-policy interventions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha

PLAN=ROOT/"benchmarks/plans/hybrid-intervention-origins-2026-11-16-v1.json"


def export(pilots):
    spec=read(PLAN);study=ROOT/"results"/spec["source"]
    source=read(study/"protocol.json")
    games=source["games"][:2] if pilots else [g for g in source["games"] if g["model"]=="world-search"]
    assert (study/("pilots.json" if pilots else "review.json")).is_file()
    out=ROOT/"results"/("local-hybrid-intervention-origins-2026-11-16-v1"+("-pilots" if pilots else ""))
    out.mkdir(exist_ok=False)
    cases={};skipped=[]
    for g in games:
        folder=study/g["id"]/"game";assert (folder/"audit.json").exists()
        rows=[json.loads(line) for line in (folder/"actor.jsonl").open()]
        eligible=[]
        for row in rows:
            n=row["learnedWorldSearch"]
            if (12<=row["ply"]<=96 and n["mode"]=="world-search" and n["original"]!=row["move"] and n["worlds"]==4
                    and n.get("nativePolicy") and row["kingGuard"]["completed"] and n["original"] in n["roll"] and row["move"] in n["roll"]):
                rank=sha256(f"hybrid-intervention-v1/{g['id']}/{row['ply']}".encode()).hexdigest()
                eligible.append((rank,row))
        if not eligible:
            skipped.append(g["id"])
            continue
        rank,row=min(eligible,key=lambda x:x[0])
        n=row["learnedWorldSearch"];ply=row["ply"]
        index=len(cases);side="white" if g["white"] else "black"
        case=dict(index=index,id=g["id"],originSeed=g["seed"],opponent=g["opponent"],side=side,ply=ply,
                  rank=rank,eligibleTurns=len(eligible),actions=[n["original"],row["move"]])
        dest=out/g["id"];dest.mkdir()
        save(dest/"proposals.json",dict(actions=case["actions"],rank=rank,scores=n,originalSeed=g["seed"]))
        # Only after locking the choice, join the position and clock transcript for the referee.
        replay=read(folder/"replay.json");frames=replay["frames"]
        prefix=[]
        for i in range(ply+1):
            before,after=frames[i:i+2];mover=i%2
            elapsed=before["clocks"][mover]+2-after["clocks"][mover]
            assert 0<=elapsed<before["clocks"][mover]
            if i<ply:
                prefix.append(dict(move=after["move"],elapsed=elapsed))
            else:
                assert after["move"]==case["actions"][1]
                case["rootSeconds"]=elapsed
        save(dest/"prefix.json",prefix)
        for color,start in (("white",0),("black",1)):
            save(dest/(color+"-private.json"),dict(side=color,clock=frames[ply]["clocks"][start],
                 observations=[f[color] for f in frames[:ply+1]],
                 ownMoves={str(i):prefix[i]["move"] for i in range(start,ply,2)}))
        board,_,_,_=position(dict(discovery=str(out.relative_to(ROOT))),case)
        from referee import fow_moves
        assert set(case["actions"]) <= {m.uci() for m in fow_moves(board)}
        cases[str(index)]=case
    save(out/"cases.json",cases)
    save(out/"review.json",dict(selectionPlanSha256=sha(PLAN),cases=len(cases),unavailable=skipped,
         sourceProtocol=sha(study/"protocol.json"),casesSha256=sha(out/"cases.json"),technicalPilot=pilots))
    print(len(cases),"distinct starting decisions and",len(skipped),"unavailable games")


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--pilots",action="store_true");a=ap.parse_args()
    with compute_slot("freeze distinct hybrid choices before joining referee positions"):
        export(a.pilots)
