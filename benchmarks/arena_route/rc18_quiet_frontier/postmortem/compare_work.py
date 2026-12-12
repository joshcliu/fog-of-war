"""Read already-sealed artifacts and compare two diagnostic work schedules."""
import json
from pathlib import Path
import sys

def read(path): return json.loads(path.read_text())

def traced(directory, pair, arm):
    data=(directory/f"{pair}-{arm}"/"roots.tsv").read_text().splitlines()
    fields=[row.split("\t") for row in data]
    fens={r[1]:r[4] for r in fields if r[0]=="root"}
    return fields,fens

def get_cases(directory):
    return {c["pair"]:c for c in read(directory/"final.json")}

def compare(low,high):
    a,b=get_cases(low),get_cases(high)
    placement=read(low/"postgame-placement.json")
    assert a.keys()==b.keys() and a.keys()=={333,351}
    cases=[]
    for p in sorted(a):
        assert a[p]["privateSHA256"]==b[p]["privateSHA256"] and a[p]["grading"]==b[p]["grading"]
        actual=a[p]["grading"]["actual"]
        outcome={}
        for arm in ("stock","candidate"):
            lo,hi=a[p]["arms"][arm],b[p]["arms"][arm]
            cols=["choice","iterations","positions","expansions","rootWorlds"]
            repeat={k:sum(x.get(k)!=y.get(k) for x,y in zip(lo["turns"][:-1],hi["turns"][:-1])) for k in cols}
            final=hi["turns"][-1]
            assert final["iterations"]==actual["iterations"] and final["postmortemAttempts"]==5200
            _,fens=traced(low,p,arm);fields,other=traced(high,p,arm)
            assert set(fens.values())==set(other.values()) and len(other)==len(fens)
            key,=placement[str(p)][arm]["truePlacementRoots"]
            index,=[i for i,fen in other.items() if fen==fens[key]]
            match,=[r for r in fields if r[0]=="reply" and r[1]==index and r[2]==a[p]["grading"]["reply"]]
            outcome[arm]={"precedingTurns":len(lo["turns"])-1, "prefixDifferences":repeat,
                 "rootFensUnchanged":True,"actualPlacementReplyExists":bool(int(match[4])),
                 "actualPlacementResponseExpanded":bool(int(match[5])),"actualPlacementReplyProbability":float(match[6]),
                 "actualPlacementRecaptures":match[8:],"actual":actual,"low":lo["turns"][-1],"high":final,"highCoverage":hi["coverage"]}
        cases.append({"pair":p,"arms":outcome})
    return cases

if __name__=="__main__":
    print(json.dumps(compare(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
