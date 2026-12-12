"""Compare incremental two-turn risks before joining archived v6 continuation outcomes."""
from bisect import bisect_left
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import subprocess
import tempfile
import numpy as np

from benchmarks.v6_contingent_escape.reconstruct import ROOT, BASE, table, save, compute_slot

OUT = ROOT/"results/local-v6-contingent-escape-panel-2026-11-21-v1"
COHORTS = {"forced-pairs-2026-11-20":30, "paired-preference-2026-11-21":186}


def read(path):
    with (gzip.open(path, "rt") if path.suffix == ".gz" else path.open()) as f:
        return json.load(f)


def decide(entry, probe):
    folder = Path(entry["folder"])
    data = read(folder/"decision.json")
    native = data["row"]
    mass = Counter()
    for fen,w in data["weightedSearchRoots"]:
        assert np.isfinite(w) and w >= 0
        if w: mass[fen] += w
    assert mass
    states = sorted(mass)
    cdf = np.cumsum([mass[fen] for fen in states])
    sample = [states[bisect_left(cdf, (j+.5)/64*cdf[-1])] for j in range(64)]
    moves = [native["move"],native["pairAlternative"]]
    values = [native["pairNativeUtility"],native["pairOtherUtility"]]
    assert all(-1.000001<=v<=1.000001 for v in values) and moves[0] != moves[1]
    evaluation = table(probe,sample,moves)
    extras = []
    for m,v in zip(moves,values):
        r = evaluation["actions"][m]
        extras.append((1+v)*(r["failedUnderPlan"]-r["immediate"])/r["worlds"])
    advantage = extras[0]-extras[1]-max(0.,values[0]-values[1])
    return dict(**entry, moves=moves, values=values, penalties=extras, margin=advantage,
                switch=advantage>.02,distinctDraws=len(set(sample)),**evaluation)


def grade(r):
    folder = Path(r["folder"])
    enrollment = read(folder/"enrollment.json")
    if isinstance(enrollment,list):
        enrollment = enrollment[-1]
        assert "reason" not in enrollment
    prefix = read(folder/"prefix.json.gz")["frames"]
    opening = hashlib.sha256(" ".join(f["move"] for f in prefix[1:9]).encode()).hexdigest()
    assert len(prefix)>=9 and opening == enrollment["opening"] and enrollment["ply"]==len(prefix)-1
    win = "1-0" if r["side"]==0 else "0-1"
    pairs = []
    failures = []
    for idx, seed in enumerate(r["seeds"]):
        rec = read(folder/f"pair-{idx}.json")
        assert rec["actions"] == dict(zip(("a","b"),r["moves"]))
        assert rec["arms"]["a"]["probes"] == rec["arms"]["b"]["probes"]
        assert rec["arms"]["a"]["startClocks"] == rec["arms"]["b"]["startClocks"]
        scores = []
        for tag in ("a","b"):
            game = read(folder/f"r{idx}-{tag}.json.gz")
            assert game["outcome"] == rec["arms"][tag]["outcome"]
            assert game["frames"][:len(prefix)] == prefix
            assert game["frames"][len(prefix)]["move"] == rec["actions"][tag]
            result = game["outcome"]["result"]
            assert result in ("1-0","0-1","1/2-1/2")
            scores.append(.5 if result=="1/2-1/2" else float(result==win))
            if game["outcome"].get("failedSide"):
                failures.append(dict(seed=seed,tag=tag,**game["outcome"]))
        pairs.append(scores)
    assert len(pairs)==4
    return dict(folder=r["folder"],opening=opening,switch=r["switch"],pairs=pairs, failures=failures)


def run():
    OUT.mkdir(exist_ok=False)
    rows = []
    seen_seeds = set()
    for name, expected in COHORTS.items():
        parent=ROOT/("results/sketch5-v6-"+name+"-v1/pilot")
        count=0
        for d in sorted(parent.glob("*/decision.json")):
            spec = read(d.parent/"spec.json")
            if spec["opponent"]!="candidate": continue
            assert spec["stage"]=="pilot"
            assert seen_seeds.isdisjoint(spec["futureSeeds"])
            seen_seeds.update(spec["futureSeeds"])
            rows.append(dict(cohort=name,folder=str(d.parent.relative_to(ROOT)),side=spec["side"],
                seeds=spec["futureSeeds"],decisionHash=hashlib.sha256(d.read_bytes()).hexdigest()))
            count+=1
        assert count==expected
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp)/"probe"
        subprocess.run(["c++","-O3","-std=c++17","-I",BASE,Path(__file__).with_name("probe.cpp"),"-o",probe],check=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            choices=list(pool.map(lambda row:decide(row,probe),rows))
    seal=OUT/"sealed-choices.json"
    save(seal,choices)
    grade_choices(seal)


def grade_choices(seal):
    choices = read(seal)
    assert Counter(r["cohort"] for r in choices) == COHORTS
    final=[grade(c) for c in choices]
    save(seal.parent/"graded.json",final)
    by_open=defaultdict(list)
    points=Counter()
    changes=[]
    for row in final:
        shift=[]
        for a,b in row["pairs"]:
            played=b if row["switch"] else a
            points["native"]+=a
            points["candidate"]+=played
            shift.append(played-a)
            if row["switch"]:
                points["nativeOnSwitch"]+=a
                points["candidateOnSwitch"]+=b
        by_open[row["opening"]].append(mean(shift))
        if row["switch"]: changes.append(row)
    change=np.array([mean(v) for v in by_open.values()])
    rng=np.random.default_rng(226124)
    ci=np.quantile(rng.choice(change,(8000,len(change))).mean(axis=1),[.025,.975]).tolist()
    counts=Counter(r["cohort"] for r in choices if r["switch"])
    durations=[r["elapsedSeconds"] for r in choices]
    result=dict(origins=len(final),openings=len(by_open),pairedFutures=sum(len(r["pairs"]) for r in final),
        switches=len(changes),switchesByCohort=counts,points=dict(points),openingBalancedGain=float(change.mean()),
        paired95=ci,anyAdditionalRisk=sum(any(p>0 for p in c["penalties"]) for c in choices),
        receiptForfeits=[f for r in final for f in r["failures"]],medianSeconds=median(durations),
        maxSeconds=max(durations),sealedSHA256=hashlib.sha256(seal.read_bytes()).hexdigest(),
        qualified=bool(len(changes)>=5 and change.mean()>=.02 and ci[0]>0))
    save(seal.parent/"summary.json",result)
    print(json.dumps(result))


if __name__ == "__main__":
    with compute_slot("Grade two-turn private defense against paired v6 continuations"):
        run()
