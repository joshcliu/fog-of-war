"""Inspect sealed actions on their factual boards; attach actual terminal results when available."""
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.correction_returns.branch import position
from benchmarks.early_trap.qualify import reference
from benchmarks.submission_composition.study import read, save
from benchmarks.compute_slot import compute_slot
from benchmarks.second_opinion.review_branches import review

def factual(path,out):
    p=read(path)
    selection=read(ROOT/"results/sketch5-wide-trap-choices-2026-11-15-v1/selection.json")
    records=[]
    for g in selection["selected"]:
        i=len(records)
        c=p["cases"][str(i)]
        assert c["actions"]==g["actions"] and c["ply"]==g["ply"]
        board,_,_,_=position(p,c)
        truth=[reference(board.fen(en_passant="fen",promoted=True),a) for a in c["actions"]]
        records.append(dict(parent=i,actions=c["actions"],ply=c["ply"],side=c["side"],source=c["originGame"],
                        true=truth,private=g["decision"]))
    save(out,records)
    print("Validated",len(records),"alternative positions.")

def outcomes(path,actual):
    p=read(path)
    result=ROOT/p["output"]
    review(result)
    rows=read(result/"rows.json")
    archive=read(actual)
    by={}
    for r in rows:
        j=r["job"]
        assert r["status"]=="complete"
        assert j==p["jobs"][j["index"]]
        key=j["parent"],j["opponent"],j["repeat"],j["action"]
        assert key not in by
        by[key]=r
    assert len(by)==len(p["jobs"])==8*len(archive)
    table=[]
    for a in archive:
        i=a["parent"]
        side=a["side"]
        for opp in ("release","misty-resolve"):
            for action in (0,1):
                pair=[by[i,opp,r,action] for r in (0,1)]
                pts=sum(.5 if x["result"]=="1/2-1/2" else float((x["result"]=="1-0")==(side=="white")) for x in pair)
                table.append(dict(parent=i,side=side,opponent=opp,action=action,move=a["actions"][action],
                                  points=pts,lengths=[x["plies"] for x in pair],outcomes=[x["result"] for x in pair]))
    ret=read(result/"comparison.json")
    for opp in ("release","misty-resolve"):
        for action,name in ((0,"firstPoints"),(1,"alternativePoints")):
            pts=sum(r["points"] for r in table if r["opponent"]==opp and r["action"]==action)
            assert ret["opponents"][opp][name]==[pts,pts]
    save(result/"wide-return-audit.json",dict(table=table,passed=len(archive)>=8 and ret["thresholdPassed"],
                                      ranksCompared=len(p["cases"]),signalsArePositionConditional=True))

if __name__=="__main__":
    mode,p,results=sys.argv[1:]
    with compute_slot("independent broad-defense tactical and terminal audit"):
        (factual if mode=="factual" else outcomes)(Path(p),Path(results))
