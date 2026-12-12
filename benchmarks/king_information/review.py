"""Evaluate the registered factual and observationally equivalent worlds separately."""
from collections import Counter, defaultdict
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.second_opinion.review_branches import review
from benchmarks.submission_composition.study import read, save, sha


def stratify(folder):
    plan = read(folder/"protocol.json")
    assert sha(folder/"protocol.json") == sha(ROOT/"benchmarks/plans"/(plan["id"]+".json")) or plan == read(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    rows = read(folder/"rows.json")
    audit = read(folder/"independent-review.json")
    assert audit["branches"] == len(rows) == 128
    table = {}
    for r in rows:
        job = r["job"]
        key = job["parent"], job["opponent"], job["repeat"], job["action"]
        assert key not in table
        table[key] = r
    strata = {}
    for sibling in (False, True):
        for opponent in ("release", "misty-resolve"):
            families = {}
            points = [0., 0.]
            possible = [0., 0.]
            evidence = []
            for c in plan["cases"].values():
                if c["sibling"] != sibling:
                    continue
                family = c["originGame"]
                assert family not in families
                gains = []
                for repeat in range(2):
                    arms = [table[c["index"],opponent,repeat,a] for a in (0,1)]
                    assert arms[0]["receipt"] == arms[1]["receipt"]
                    lo, hi = [], []
                    for a,r in enumerate(arms):
                        score = r["result"]
                        if score == "*":
                            assert r["status"] == "censored"
                            l,h = 0.,1.
                        else:
                            assert score in ("1-0","0-1","1/2-1/2") and r["status"] == "complete"
                            l=h=.5 if score == "1/2-1/2" else float((score=="1-0")==(c["side"]=="white"))
                        lo.append(l); hi.append(h)
                        points[a]+=l; possible[a]+=h
                    gains.append(lo[1]-hi[0])
                    evidence.append(dict(case=c["index"], family=family, side=c["side"], actions=c["actions"],
                                         repeat=repeat, ids=[r["job"]["index"] for r in arms],
                                         conservativeGain=gains[-1]))
                families[family] = statistics.mean(gains)
            assert len(families) == 8
            rng = random.Random(117904321)
            values = list(families.values())
            draws = sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(5000))
            strata["alternate" if sibling else "factual",opponent] = dict(
                nativePoints=[points[0],possible[0]], candidatePoints=[points[1],possible[1]],
                comparisons=16, meanGain=statistics.mean(values), paired95=[draws[124],draws[4874]],
                families=families, matched=evidence)
    complete = all(r["status"] == "complete" for r in rows)
    passed = complete and all(strata["factual",o]["paired95"][0]>0 and strata["alternate",o]["meanGain"]>=0
                              for o in ("release","misty-resolve"))
    result = dict(passed=passed, completed=sum(r["status"]=="complete" for r in rows),
                  endings=dict(Counter(r["reason"] for r in rows)), legalPlies=audit["verifiedLegalPlies"],
                  strata={f"{world}/{opp}":s for (world,opp),s in strata.items()},
                  strengthGames=0)
    save(folder/"king-information-review.json",result)
    print({k:(v["nativePoints"],v["candidatePoints"],v["paired95"]) for k,v in result["strata"].items()},passed)


if __name__ == "__main__":
    with compute_slot("audit all King Information continuation clocks and paired outcomes"):
        folder = Path(sys.argv[1])
        if not (folder/"independent-review.json").exists():
            review(folder)
        stratify(folder)
