"""Use the frozen two-opponent continuation harness and pair outcomes by original game family."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import random
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.correction_returns import survival_study


def compare(plan, rows):
    table={}
    for row in rows:
        j=row["job"]
        assert j==plan["jobs"][j["index"]] and row["status"] in ("complete","censored")
        key=j["parent"],j["opponent"],j["repeat"],j["action"]
        assert key not in table
        table[key]=row
    assert len(table)==len(plan["jobs"])
    result={}
    for opponent in ("release","misty-resolve"):
        totals=[[0.,0.],[0.,0.]]
        gains=defaultdict(list)
        for case in plan["cases"].values():
            for repeat in range(2):
                arms=[table[case["index"],opponent,repeat,a] for a in (0,1)]
                assert arms[0]["receipt"]==arms[1]["receipt"]
                bounds=[]
                for action,arm in enumerate(arms):
                    score=arm["result"]
                    assert score in ("1-0","0-1","1/2-1/2","*")
                    point=.5 if score=="1/2-1/2" else float((case["side"]=="white")==(score=="1-0"))
                    lo,hi=(0.,1.) if score=="*" else (point,point)
                    totals[action][0]+=lo
                    totals[action][1]+=hi
                    bounds.append((lo,hi))
                gains[case["originGame"]].append(bounds[1][0]-bounds[0][1])
        families=list(gains.values())
        def mean(sample):
            return sum(map(sum,sample))/sum(map(len,sample))
        rng=random.Random(117904321)
        draws=sorted(mean(rng.choices(families,k=len(families))) for _ in range(5000))
        result[opponent]=dict(families=len(families),comparisons=sum(map(len,families)),
                              firstPoints=totals[0],alternativePoints=totals[1],conservativePairedGain=mean(families),
                              interval=[draws[124],draws[4874]],gainByFamily=gains)
    return dict(opponents=result,statuses=Counter(r["status"] for r in rows),
                thresholdPassed=all(s["interval"][0]>0 for s in result.values()),
                diagnosticOnly=plan["diagnosticOnly"],fullGameStrength=False)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--plan",required=True,type=Path)
    with patch.object(survival_study,"compare_survival",compare):
        survival_study.main(p.parse_args().plan.resolve())
