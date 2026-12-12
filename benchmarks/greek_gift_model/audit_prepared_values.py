"""Read-only analysis of prepared values and private decisions after the move fork."""
from collections import Counter, defaultdict
from itertools import combinations, groupby
from pathlib import Path
from statistics import correlation, mean, median
import gzip
import json

from benchmarks.greek_gift_model.opening_book import OpeningBook

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/"results/sketch5-v7-prepared-opening-positions-2026-11-22-v1"
FORKS = ROOT/"results/sketch5-v7-bf4-c4-forks-2026-11-22-v1/forks"


def ranks(values):
    result = [0.]*len(values)
    for _, group in groupby(sorted(range(len(values)),key=values.__getitem__),key=values.__getitem__):
        indices=list(group)
        start=sum(v<values[indices[0]] for v in values)
        for i in indices:
            result[i]=start+(len(indices)-1)/2
    return result


def main():
    plan=json.loads((OUT/"protocol.json").read_bytes())
    cases=json.loads((ROOT/plan["inputs"]).read_bytes())
    audit={}
    for i,c in enumerate(cases):
        r=json.loads((OUT/"teachers"/str(i)/"teacher.json").read_bytes())
        assert r["key"]==c["key"]
        values=r["values"]
        choices=[x["choice"] for x in r["runs"]]
        vectors=[ranks([x["openingActionValues"][k] for k in sorted(values)]) for x in r["runs"]]
        cors=[correlation(a,b) for a,b in combinations(vectors,2) if len(set(a))>1 and len(set(b))>1]
        audit[c["key"]]=dict(side=c["side"],group=c["group"],turn=c["turn"],teacherChoices=choices,
             agreeingTeachers=max(Counter(choices).values()),medianRankCorrelation=median(cors) if cors else None,
             rootActions=len(values),topValues=sorted(values.items(),key=lambda kv:-kv[1])[:4])
    forks={}
    for arm in ("Bf4","c4"):
        seats=defaultdict(lambda:dict(opponentMoves=Counter(),ownThirdMoves=Counter()))
        for path in sorted(FORKS.glob("*/"+arm+".json.gz")):
            with gzip.open(path,"rt") as f: frames=json.load(f)["frames"]
            b=OpeningBook({},"white",0)
            for ply in (0,2,4):
                key=b.observe([r["white"] for r in frames[max(0,ply-1):ply+1]])
                b.commit(frames[ply+1]["move"])
            seats[key]["opponentMoves"][frames[4]["move"]]+=1
            seats[key]["ownThirdMoves"][frames[5]["move"]]+=1
        assert sum(sum(x["opponentMoves"].values()) for x in seats.values())==28
        forks[arm]=seats
    report=dict(positions=audit,forks=forks,unanimous=sum(r["agreeingTeachers"]==4 for r in audit.values()),
                atLeastThree=sum(r["agreeingTeachers"]>=3 for r in audit.values()),
                medianPositionRankCorrelation=median(r["medianRankCorrelation"] for r in audit.values()
                                                    if r["medianRankCorrelation"] is not None))
    (ROOT/"results/local-v7-prepared-opening-value-review-2026-11-22-v1.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":main()
