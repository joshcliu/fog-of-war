"""Attribute measured construction time on archived private turns at each work budget."""
import json
from pathlib import Path
from statistics import median
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_carried_overlap.review import read, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_streamed_search.study import packets

def review(out):
    cfg=read(out/"protocol.json")
    assert sha(out/"protocol.json")==sha(ROOT/"benchmarks/plans"/(cfg["id"]+".json"))
    assert read(out/"completion.json")["statuses"]==[0]*len(cfg["cases"])
    build=read(out/"build.json")
    assert build["sha256"]==sha(out/"brain") and all(sha(out/"sources"/k)==v for k,v in build["sources"].items())
    result={}
    for rounds in (0,24):
        rows=[]
        for i,case in enumerate(cfg["cases"]):
            record=read(out/f"case-{i}-{rounds}.json");_,stream=packets(case)
            row=record["row"]
            assert record["case"]==case and record["rounds"]==rounds and row["seq"]==case["turn"]
            assert record["bank"]==stream[-1][2] and (row["choice"]=="-" or row["choice"] in stream[-1][3])
            if row["choice"]=="-":continue
            keys=("harvestSeconds","registrySeconds","scoreRootsSeconds","groupSeconds")
            assert 0<=sum(row[k] for k in keys)<=row["constructionSeconds"]+1e-8
            full=row["carriedWorlds"]-row["offPathWorlds"]>=256
            t=row["harvestSeconds"]+(row["registrySeconds"]+row["groupSeconds"] if full else 0.)
            rows.append(dict(case=i,covered=full,construction=row["constructionSeconds"],rootScoring=row["scoreRootsSeconds"],
                transferable=t,eligibleShare=t/row["constructionSeconds"],
                rootScoringShare=row["scoreRootsSeconds"]/row["constructionSeconds"],roots=row["rootWorlds"],
                belief=row["beliefSeconds"],shareOfSearchAndBelief=t/(row["searchSeconds"]+row["beliefSeconds"])))
        result[str(rounds)]=dict(searched=len(rows),positions=rows,covered=sum(r["covered"] for r in rows),
            medianRootScoringFraction=median(r["rootScoringShare"] for r in rows),
            medianEligibleSeconds=median(r["transferable"] for r in rows), medianRootScoringSeconds=median(r["rootScoring"] for r in rows),
            medianEligibleFraction=median(r["eligibleShare"] for r in rows),
            medianTurnEligibleFraction=median(r["shareOfSearchAndBelief"] for r in rows))
    return result


if __name__=="__main__":
    with compute_slot("Verify actual private clock search stage profiles"):
        result=review(Path(sys.argv[1]))
        with Path(sys.argv[2]).open("x") as f:json.dump(result,f,indent=2);f.write("\n")
        for k,row in result.items():print(k,{k:v for k,v in row.items() if k!="positions"})

