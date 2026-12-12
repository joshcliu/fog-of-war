"""Audit sealed choices and compare within-position rankings against actual terminal returns."""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.contextual_search.return_policy import OUT
from benchmarks.contextual_search.return_study import panels


def main():
    seal=read(OUT/"seal.json")
    assert all(sha(OUT/k)==v for k,v in seal.items())
    manifest=read(OUT/"manifest.json")["games"]
    for field in ("seed","opening"):
        keys=[{str(g[field]) for g in manifest[s]} for s in ("train","test")]
        assert keys[0].isdisjoint(keys[1])
    choices=read(OUT/"choices.json")
    primary=read(OUT/"review.json")
    summary={}
    for panel,p,_ in panels():
        outcomes=defaultdict(dict)
        registered={(j["parent"],j["repeat"],j["opponent"],j["action"]):j for j in p["jobs"]}
        assert len(registered)==len(p["jobs"])
        for key,j in registered.items():
            rec=read(ROOT/p["output"]/f"branch-{j['index']:04d}"/"result.json")
            assert rec["job"]==j and rec["status"]=="complete"
            c=p["cases"][str(j["parent"])]
            y={"1-0":int(c["side"]=="white"),"0-1":int(c["side"]=="black"),"1/2-1/2":.5}[rec["result"]]
            outcomes[c["id"],j["opponent"],c["actions"][j["action"]]][j["repeat"]]=y
        rows=[r for r in choices if r["panel"]==panel]
        stats={}
        for op in p["opponents"]:
            scores=Counter()
            rank=defaultdict(Counter)
            for r in rows:
                returns={m:sum(outcomes[r["id"],op,m].values()) for m in r["branches"]}
                for policy in ("direct","native","contingent"):
                    scores[policy]+=returns[r[policy]]
                for m,n in combinations(sorted(returns),2):
                    delta=returns[m]-returns[n]
                    for name,x,y in (("direct",r["rootValues"][m],r["rootValues"][n]),
                                     ("contingent",r["branches"][m]["value"],r["branches"][n]["value"])):
                        label="observedTie" if delta==0 else "tiedPrediction" if x==y else "agreed" if (x-y)*delta>0 else "opposed"
                        rank[name][label]+=1
            assert dict(scores)==primary["panels"][panel]["scores"][op]["points"]
            assert scores["native"]==read(ROOT/p["output"]/"independent-review.json")["scores"][op]["points"]["native"]
            stats[op]=dict(totals=scores,rankCounts=rank)
        summary[panel]=stats
    save(OUT/"independent-ranking-review.json",dict(choiceHash=seal["choices.json"],panels=summary,
        interpretation="Each action pair within a private position gets one vote per opposing style. The terminal ordering of two/four repeats is noisy. These measures are descriptive and do not change the gate."))
    print(summary)


if __name__=="__main__":
    with compute_slot("audit sealed move rankings against terminal continuations"):
        main()
