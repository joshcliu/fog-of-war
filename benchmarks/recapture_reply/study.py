"""Seal private recapture decisions, then score them against archived play and fresh families."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import random
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.recapture_reply.policy import assess, costs
from benchmarks.recapture_reply.qualify import qualify
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard

def measure(task):
    spec, offer, trace_name, group = task
    folder = ROOT / spec["folder"]
    row = next(r for r in map(json.loads,(folder/trace_name).open()) if r["ply"] == offer["ply"])
    begin = perf_counter()
    answer = assess(row,offer)
    return dict(group=group, folder=spec["folder"], seed=spec["seed"], side=spec["side"],
        ply=row["ply"], digest=row["digest"], actions=[offer["native"],offer["choice"]],
        seconds=perf_counter()-begin, **answer)

def score_branches(private, audit):
    by_origin = {(r["folder"],r["ply"]):r for r in private}
    results = {}
    cases = []
    for c in audit["cases"]:
        folder = "results/"+c["origin"]+"/game"
        r = by_origin[folder,c["ply"]]
        assert r["actions"] == c["actions"]
        cases.append(dict(parent=c["parent"], folder=folder, accepted=r["accept"],
                          costs=[r[k]["sumPawns"] for k in ("native","attack")],
                          worlds=r["native"]["worlds"], factual=c["labels"], points=c["points"]))
    for opponent in ("release","misty-resolve"):
        differences = []
        native = chosen = 0.
        for r in cases:
            old, new = r["points"][opponent]
            retained = new if r["accepted"] else old
            native += old
            chosen += retained
            differences.append((retained-old)/2.)
        rng = random.Random(126411006)
        draws = sorted(sum(rng.choices(differences,k=len(cases)))/len(cases) for _ in range(5000))
        results[opponent] = dict(native=native, chosen=chosen, outOf=2*len(cases),
                                 gain=sum(differences)/len(cases), interval=[draws[124],draws[4874]])
    return cases, results

def factual(record):
    replay = read(ROOT / record["folder"] / "replay.json")
    b = FowBoard()
    for f in replay["frames"][1:record["ply"]+1]:
        b.push_uci(f["move"])
    assert replay["frames"][record["ply"]+1]["move"]==record["actions"][0]
    fen = b.fen(promoted=True, en_passant="fen")
    return [costs([fen],a)["sumPawns"] for a in record["actions"]]

def main(path):
    plan = read(path)
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"registration.json",dict(plan=sha(path),sources=plan["pins"]))
    for rel, pin in plan["pins"].items():
        assert sha(ROOT/rel)==pin,rel
    save(out/"regressions.json",qualify())
    dev = read(ROOT/plan["developmentOffers"])
    val = read(ROOT/plan["independentOffers"])
    groups = read(ROOT/plan["independentDesign"])["groups"]
    tasks = [(r["game"],r["first"],"opponent.jsonl","development") for r in dev if r["first"]]
    for r in val:
        if "ordinary" in r["chosen"]:
            group = next(i for i, names in enumerate(groups,1) if r["game"]["cohort"] in names)
            tasks.append((r["game"],r["chosen"]["ordinary"],"candidate.jsonl","validation"+str(group)))
    dev_seeds = {r["game"]["seed"] for r in dev}
    assert not dev_seeds.intersection(r["game"]["seed"] for r in val)
    with ProcessPoolExecutor(plan["workers"]) as pool:
        private = list(pool.map(measure,tasks,chunksize=2))
    save(out/"private.json",private)
    audit = read(ROOT/plan["branchReturns"])
    cases, results = score_branches(private,audit)
    factual_labels = {}
    for r in read(ROOT/plan["developmentOutcomes"]):
        factual_labels[r["game"]["folder"]] = r["truth"]
    for r in read(ROOT/plan["independentOutcomes"]):
        for e in r["evidence"]:
            if e["arm"]=="ordinary":
                factual_labels[r["game"]["folder"]] = e["labels"]
    examined = []
    summaries = {}
    for name in ("development","validation1","validation2"):
        cell = [r for r in private if r["group"]==name]
        summary = Counter()
        for r in cell:
            before, after = factual(r)
            labels = factual_labels[r["folder"]]
            change = labels[1]=="W" and labels[0]!="W"
            worsened = after>before
            improved = after<before
            accepted = r["accept"]
            summary.update(offers=1, accepted=int(accepted), newForcedBefore=int(change),
                newForcedRetained=int(change and accepted), actualExtraDebtUnfiltered=int(worsened),
                actualExtraDebtAccepted=int(worsened and accepted), actualCheaperBefore=int(improved),
                actualCheaperRetained=int(improved and accepted))
            examined.append(dict(folder=r["folder"], ply=r["ply"], actions=r["actions"], actualDebt=[before,after],
                                 accepted=accepted,labels=labels))
        summaries[name] = dict(summary)
    elapsed = sorted(r["seconds"] for r in private)
    dev_accept = sum(r["accepted"] for r in cases)
    recovered = sum(r["accepted"] and r["factual"]==["-","W"] for r in cases)
    dev_pass = dev_accept>=6 and recovered>=1 and all(v["chosen"]>=v["native"] for v in results.values())
    valid_pass = all(s["newForcedRetained"]>=1 and s["actualExtraDebtAccepted"]<s["actualExtraDebtUnfiltered"]
                     for g,s in summaries.items() if g.startswith("validation"))
    save(out/"factual.json", examined)
    save(out/"development-branches.json",cases)
    stats = dict(development=results,acceptedDevelopmentBranches=dev_accept,retainedDevelopmentWins=recovered,
                 groups=summaries,medianSeconds=elapsed[len(elapsed)//2],p99Seconds=elapsed[int(.99*len(elapsed))],
                 developmentPassed=dev_pass,independentPassed=valid_pass,
                 freshContinuationsEligible=dev_pass and valid_pass and elapsed[int(.99*len(elapsed))]<.1)
    save(out/"summary.json",stats)
    print(json.dumps(stats))

if __name__=="__main__":
    with compute_slot("private three-ply recapture comparison and held-out tactical audit"):
        main(Path(sys.argv[1]))
