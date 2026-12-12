"""Audit the completed held-out forks from the original replay files."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_exchange_forks.study import ARMS, PLAN, forks, read, report, shared


def material(diagram,side):
    value={"p":1,"n":3,"b":3,"r":5,"q":9,"k":0}
    white=sum(value[p.lower()]*(1 if p.isupper() else -1) for p in diagram if p!="-")
    return white if side=="white" else -white


def main():
    plan=read(PLAN)
    out=ROOT/plan["output"]
    roster=read(ROOT/plan["roster"])["cases"]
    rows=[]
    for i,case in enumerate(roster):
        folder=out/"forks"/str(i)
        row=read(folder/"receipt.json")
        assert (row["id"],row["seed"])==(case["id"],case["seed"])
        for arm in ARMS:
            receipt=row["branches"][arm]
            with gzip.open(folder/(arm+".json.gz"),"rt") as stream:
                game=json.load(stream)
            result=game["outcome"]
            assert result==receipt["outcome"] and game["frames"][:case["ply"]+1]==case["prefix"]
            forks.audit_frames(dict(frames=game["frames"],**result),800)
            points=.5 if result["result"]=="1/2-1/2" else float((result["result"]=="1-0")==(case["side"]=="white"))
            assert points==receipt["score"]
            cutoff=case["ply"]+4
            receipt["fourPlyChange"]=(material(game["frames"][cutoff]["board"],case["side"])-
                material(case["prefix"][-1]["board"],case["side"])) if len(game["frames"])>cutoff else None
        rows.append(row)
    summary=report(rows,plan)
    assert summary==read(out/"result.json")
    field=[r for r in rows if not r["illustration"]]
    details=[]
    for r in field:
        a,b=(r["branches"][arm] for arm in ARMS)
        focal=b["focal"]
        details.append(dict(id=r["id"],side=r["side"],old=a["focal"].get("move"),new=focal.get("move"),
               scores=[a["score"],b["score"]],materialAtFourPlies=[a["fourPlyChange"],b["fourPlyChange"]],
               finished=focal.get("exchangeCompleted",0),expansions=focal.get("exchangeExpansions",0),
               maxCaptures=focal.get("exchangeMaxCaptures",0)))
    group={}
    for label,subset in (("all",details),("changed",[r for r in details if r["old"]!=r["new"]]),("same",[r for r in details if r["old"]==r["new"]])):
        pairs=[r["scores"] for r in subset]
        group[label]=dict(count=len(pairs),points=[sum(p[i] for p in pairs) for i in range(2)],
                          improved=sum(b>a for a,b in pairs),worse=sum(b<a for a,b in pairs),
                          transitions=dict(Counter(str(tuple(p)) for p in pairs)))
    durations={a:median(r["branches"][a]["focal"]["replySeconds"] for r in field if "replySeconds" in r["branches"][a]["focal"]) for a in ARMS}
    audit=dict(summary=summary,groups=group,medianFocalSeconds=durations,cases=details,illustrationReceipts=[r for r in rows if r["illustration"]])
    shared.save(out/"replay-audit.json",audit)
    print(json.dumps({k:audit[k] for k in ("summary","groups","medianFocalSeconds")},indent=2))


if __name__=="__main__":
    main()

