"""Compare a privacy-triggered king move with always moving the king and with native play."""
from collections import defaultdict
from pathlib import Path
import random
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.second_opinion.review_branches import review
from benchmarks.submission_composition.study import read, save


def analyze(out):
    p = read(out/"protocol.json")
    assert p == read(ROOT/"benchmarks/plans"/(p["id"]+".json"))
    if not (out/"independent-review.json").exists():
        review(out)
    rows = read(out/"rows.json")
    assert len(rows) == len(p["jobs"]) == read(out/"independent-review.json")["branches"]
    if any(r["status"] != "complete" for r in rows):
        save(out/"privacy-review.json",dict(passed=False,reason="censored continuation"))
        return
    observed = {(r["job"]["parent"],r["job"]["opponent"],r["job"]["repeat"],r["job"]["action"]):r for r in rows}
    pool = read(ROOT/p["discovery"]/"selection.json")["pool"]
    # Analysis weights are the shares in the original first-offer population.
    cells = defaultdict(int)
    for r in pool:
        cells[r["cohort"],r["side"],r["group"]] += 1
    results = {}
    for opp in ("release","misty-resolve"):
        gains = defaultdict(list)
        evidence = []
        for case in p["cases"].values():
            scores = []
            for repeat in range(2):
                arms = [observed[case["index"],opp,repeat,a] for a in (0,1)]
                assert arms[0]["receipt"] == arms[1]["receipt"] and arms[0]["job"]["seed"] == arms[1]["job"]["seed"]
                scores.append([.5 if row["result"]=="1/2-1/2" else
                               float((row["result"]=="1-0")==(case["side"]=="white")) for row in arms])
            gain = mean(b-a for a,b in scores)
            gains[case["cohort"],case["side"],case["group"]].append(gain)
            evidence.append(dict(game=case["originGame"],gain=gain,actions=case["actions"],ply=case["ply"],scores=scores,group=case["group"]))
        assert set(gains) == set(cells)
        def policy(d,control):
            return sum(cells[k]/len(pool)*mean(v)*(1 if k[2]=="gain" else 0) for k,v in d.items()) if control=="native" else -sum(cells[k]/len(pool)*mean(v) for k,v in d.items() if k[2]=="control")
        rng = random.Random(121120097)
        report = {}
        for control in ("native","alwaysKing"):
            draws = sorted(policy({k:rng.choices(v,k=len(v)) for k,v in gains.items()},control) for _ in range(5000))
            report[control] = dict(mean=policy(gains,control),family95=[draws[124],draws[4874]])
        results[opp]=dict(gains=report,positions=evidence)
    passed=all(r["family95"][0]>0 for arm in results.values() for r in arm["gains"].values())
    save(out/"privacy-review.json",dict(passed=passed,opponents=results,branches=len(rows),firstOfferPool=len(pool),
                                      strengthMeasured=False))
    print({o:r["gains"] for o,r in results.items()},passed)


if __name__ == "__main__":
    with compute_slot("review terminal outcomes for king concealment and the always-king control"):
        analyze(Path(sys.argv[1]))
