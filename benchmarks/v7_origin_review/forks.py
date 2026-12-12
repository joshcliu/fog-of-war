"""Recompute scores and upside/downside transitions from every terminal fork replay."""
from collections import Counter
import gzip
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"results/sketch5-v7-origin-forks-96-2026-11-23-v3"
DEST=ROOT/"results/local-v7-origin-forks-review-2026-11-23-v3.json"


def read(path):
    return json.loads(path.read_bytes())


def review(path):
    result=read(path/"result.json")
    assert result["status"]=="complete"
    cases=read(path/"selected.json")
    assert len(cases)==24
    transitions=Counter()
    points=Counter()
    example={}
    for index,case in enumerate(cases):
        folder=path/"forks"/str(index)
        for rep in range(2):
            pair=read(folder/f"pair-{rep}.json")
            branches=pair["arms"]
            s=[]
            for arm in ("native","expert"):
                b=branches[arm]
                assert all(abs(x-y)<1e-5 for x,y in zip(b["postDecisionClocks"],case["postDecisionClocks"],strict=True))
                with gzip.open(folder/f"r{rep}-{arm}.json.gz","rt") as f:
                    replay=json.load(f)
                frames=replay["frames"]
                assert frames[case["ply"]+1]["move"]==case[arm]
                assert replay["outcome"]==b["outcome"]
                outcome=replay["outcome"]["result"]
                value=.5 if outcome=="1/2-1/2" else float((outcome=="1-0")==(case["side"]=="white"))
                points[arm]+=value
                s.append(value)
            label={1:"W",.5:"D",0:"L"}
            key=label[s[0]]+" to "+label[s[1]]
            transitions[key]+=1
            if key not in example and s[0]!=s[1]:
                example[key]=dict(id=case["id"],side=case["side"],ply=case["ply"],leader=case["native"],final=case["expert"],stream=rep)
    assert points==result["points"] and transitions.total()==48
    return dict(cutoffLeaderToFinalMove=transitions,points=points,examples=example,paired95=result["interval"])


if __name__=="__main__":
    result=review(SOURCE)
    if DEST.exists():
        assert read(DEST)==result
    else:
        with DEST.open("x") as f:
            json.dump(result,f,indent=2)
            f.write("\n")
    print(json.dumps(result,indent=2))
