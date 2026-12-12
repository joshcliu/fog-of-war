"""Estimate the value of style-specific supervision before training an identifier."""
from pathlib import Path
from collections import Counter
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN=ROOT/"benchmarks/plans/local-opponent-conditioned-returns-2026-11-14-v1.json"
OPPONENTS=("release","misty-resolve")


def score_repeats(base, repeats, hashes):
    ledger={}
    for j in base["jobs"]:
        if j["repeat"] not in repeats:
            continue
        path=ROOT/base["output"]/f"branch-{j['index']:04d}"/"result.json"
        r=read(path)
        assert r["job"]==j and r["status"]=="complete"
        result=r["result"]
        assert result in ("1-0","0-1","1/2-1/2")
        side=base["cases"][str(j["parent"])]["side"]
        key=j["parent"],j["opponent"],j["repeat"],j["action"]
        assert key not in ledger
        ledger[key]=.5 if result=="1/2-1/2" else float((result=="1-0")== (side=="white"))
        hashes[j["index"]]=sha(path)
    assert len(ledger)==len(base["cases"])*len(repeats)*4
    return ledger


def main():
    plan=read(PLAN)
    base=read(ROOT/plan["input"])
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    hashes={}
    development=score_repeats(base,(0,1),hashes)
    choices=[]
    for c in base["cases"].values():
        k=c["index"]
        gaps={o:sum(development[k,o,i,1]-development[k,o,i,0] for i in (0,1)) for o in OPPONENTS}
        choices.append(dict(parent=k, actions=c["actions"], calibrationGain=gaps, pooled=sum(gaps.values())>0,
                            byOpponent={o:gaps[o]>0 for o in OPPONENTS}))
    save(out/"choices.json",choices)
    test=score_repeats(base,(2,3),hashes)
    totals={o:Counter() for o in OPPONENTS}
    differences=[]
    for row in choices:
        d=0
        for o in OPPONENTS:
            k=row["parent"]
            for i in (2,3):
                t=totals[o]
                t["original"]+=test[k,o,i,0]
                pooled=test[k,o,i,int(row["pooled"])]
                conditional=test[k,o,i,int(row["byOpponent"][o])]
                t["knownOpponent"]+=conditional
                t["pooled"]+=pooled
                t["comparisons"]+=1
                d+=conditional-pooled
        differences.append(d)
    rng=random.Random(11426172)
    boots=sorted(sum(rng.choices(differences,k=len(differences))) for _ in range(5000))
    ci=[boots[int((len(boots)-1)*p)] for p in (.025,.975)]
    passed=all(t["knownOpponent"]>t["original"] for t in totals.values()) and ci[0]>0
    result=dict(parents=len(choices),totals=totals,styleDisagreements=sum(r["byOpponent"][OPPONENTS[0]]!=r["byOpponent"][OPPONENTS[1]] for r in choices),
                incrementalPoints=sum(differences), incrementalPointInterval=ci,passed=passed,
                protocolSha=sha(PLAN),sourceSha=sha(Path(__file__)),choicesSha=sha(out/"choices.json"))
    save(out/"branches.json", hashes)
    save(out/"result.json", result)
    print(result)


if __name__=="__main__":
    with compute_slot("opponent-conditional action values across paired repeats"):
        main()
