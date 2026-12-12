"""Audit Misty #9 on the frozen opponent seat of two completed v6 match cohorts."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.reply_order.bare_king_incidence import audit

COHORTS=("sketch5-v6-covered-solve-2026-11-21-v1","sketch5-v6-sibling-scores-matches-2026-11-21-v1")
OUTPUT="results/local-v6-misty-bare-king-2026-11-21-v1.json"

def main():
    summaries={}
    for cohort in COHORTS:
        cases=[];games=turns=0
        for score_path in sorted((ROOT/"results"/cohort/"match").glob("*/score.json")):
            score=json.loads(score_path.read_bytes());folder=score_path.parent
            side="black" if score["color"]=="white" else "white"
            with gzip.open(folder/"replay.json.gz","rt") as f: game=json.load(f)
            frames=game["frames"]
            moves={i:frames[i+1]["move"] for i in range(int(side=="black"),len(frames)-1,2)}
            private=audit(folder.name,frames,side,[x[side] for x in frames],moves)
            games+=1;turns+=private["turns"]
            if private["admitted"]:
                points={"1-0":float(side=="white"),"0-1":float(side=="black"),"1/2-1/2":.5}[game["result"]]
                cases.append(dict(**private,points=points,reason=game["reason"],totalPlies=len(frames)-1))
        assert games==100
        summaries[cohort]=dict(games=games,turns=turns,cases=cases,points=sum(c["points"] for c in cases),
                               wdl=[sum(c["points"]==n for c in cases) for n in (1,.5,0)])
    with (ROOT/OUTPUT).open("x") as f:json.dump(summaries,f,indent=2);f.write("\n")
    print({k:(v["games"],len(v["cases"]),v["wdl"]) for k,v in summaries.items()})

if __name__=="__main__":
    with compute_slot("v6-misty-bare-king-audit"):main()
