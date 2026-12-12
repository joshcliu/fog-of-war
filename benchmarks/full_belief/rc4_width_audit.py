"""How much work per sampled world was available in the 24 RC4-v5 games?"""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from statistics import median

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def material(frame,white):
    values=dict(p=1,n=3,b=3,r=5,q=9,k=0)
    return sum((1 if x.isupper()==white else -1)*values[x.lower()]
               for x in frame["board"] if x.lower() in values)


def main():
    parent=ROOT/"results/sketch5-fast-material-games-2026-11-18-v1"
    cohort=sorted((parent/"memory").glob("population-frozen-*/game"))
    assert len(cohort)==24
    work=defaultdict(list);scores=Counter();trajectories=[]
    for game in cohort:
        result=read(game/"summary.json");score=result["score"];scores[str(score)]+=1
        history=read(game/"replay.json");white=result["color"]=="white";frames=history["frames"]
        assert result["plies"]==len(frames)-1
        trajectories.append(dict(game=result["id"],points=score,terminal=result["plies"],
                                 material={str(p):material(frames[p],white) for p in (16,32,48,64) if p<len(frames)}))
        for name,n in (("candidate",128),("opponent",32)):
            for row in map(json.loads,(game/(name+".jsonl")).read_text().splitlines()):
                if row["source"]=="search" and len(row["roots"])==n:
                    work[name].append((row["treeNodes"],row["iterations"],row["treeNodes"]/n))
    performance={k:dict(fullWidthTurns=len(rows),nodes=median(r[0] for r in rows),
                        solverPasses=median(r[1] for r in rows),nodesPerRoot=median(r[2] for r in rows))
                 for k,rows in work.items()}
    deficits={}
    for p in ("16","32","48","64"):
        counts=[]
        for s in (0.,.5,1.):
            vals=[r["material"][p] for r in trajectories if r["points"]==s and p in r["material"]]
            counts.append(dict(outcome=s,alive=len(vals),behind=sum(v<0 for v in vals),downAtLeastRook=sum(v<=-5 for v in vals),median=median(vals) if vals else None))
        deficits[p]=counts
    result=dict(performance=performance, materialByPly=deficits, games=trajectories, parent=sha(parent/"review.json"),
                notice="Different reached positions and different decision counts. Stored nodes per root is an aggregate width allocation, never a measured line depth. Material is omniscient diagnostic only, among games that reached the specified ply.")
    save(ROOT/"results/local-rc4-width-and-material-2026-11-18-v1.json",result)
    print(performance,deficits)


if __name__=="__main__":
    with compute_slot("audit breadth and earlier material in the 24 v5 matches"):main()
