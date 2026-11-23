"""Freeze game-, seed- and opening-disjoint simulated private-history datasets."""
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

STUDY = "sketch5-v6-sim-belief-2026-11-21-v1"
MANIFEST = Path("results/local-v6-sim-belief-inputs-2026-11-21-v1.json")
OLD = "results/local-raw-root-scorer-2026-11-13-v1/raw-2101132001.npz"
ARCHIVES = ("common-action covered-solve entry-chance king-horizon opponent-response "
            "opportunity-spread sibling-scores-matches survival-exchange misty-issues-8-16 "
            "phase-clock-50 white-opening-replication").split()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def moves(frames):
    return [f["move"] for f in frames[1:]]


def family(uci):
    return digest(" ".join(uci[:8]).encode())


def main():
    public = json.loads(Path("results/local-inventory-learning-data-freeze-2026-11-13-v1/inventory.json").read_text())
    old_families = set()
    for g in public["games"]:
        if g["split"] in ("train", "validation", "val"):
            old_families.add(family(moves(json.loads(Path(g["path"]).read_bytes())["frames"])))
    games = []
    seen = set()
    excluded = Counter()
    archives = [("v6", f"sketch5-v6-{a}-2026-11-21-v1") for a in ARCHIVES]
    archives += [("external", f"sketch5-rc1-historical-{a}-2026-11-19-v1") for a in ("population", "replication")]
    for typ, archive in archives:
        for p in sorted((Path("results") / archive / "match").glob("*/replay.json.gz")):
            spec = json.loads(p.with_name("spec.json").read_bytes())
            if typ == "external" and spec["arm"] != "reserve":
                continue
            data = p.read_bytes()
            uci = moves(json.loads(gzip.decompress(data))["frames"])
            if len(uci) <= 9 or any(not isinstance(m, str) for m in uci):
                excluded["tooShortOrIncomplete"] += 1
                continue
            trajectory = digest(" ".join(uci).encode())
            if trajectory in seen:
                excluded["duplicateTrajectory"] += 1
                continue
            seen.add(trajectory)
            fam = family(uci)
            bucket = int(fam[:8], 16) % 10
            panel = "opponents" if typ == "external" else ("openings" if bucket < 2 else "validation" if bucket == 2 else "train")
            if panel in ("opponents", "openings") and fam in old_families:
                excluded["oldFitOpening"] += 1
                continue
            games.append(dict(path=str(p), sha256=digest(data), family=fam, seed=spec["seed"],
                              botSeeds=sorted({spec.get(key,spec["seed"]) for key in ("seed","whiteSeed","blackSeed")}),
                              split=panel, seats=[spec["color"]] if typ=="external" else ["white","black"],
                              opponent=spec["opponent"] if typ=="external" else "v6-family"))
    # Seed and opening splits are independent. Where a seed spans panels, use
    # a seed hash to select its owner without looking at any game labels.
    parents = {}
    def root(x):
        parents.setdefault(x,x)
        while parents[x]!=x:
            parents[x]=parents[parents[x]]
            x=parents[x]
        return x
    for g in games:
        for s in g["botSeeds"]:
            a,b=root(g["seed"]),root(s)
            parents[max(a,b)]=min(a,b)
    usage = defaultdict(set)
    for g in games:
        usage[root(g["seed"])].add(g["split"])
    owner = {key:sorted(names)[int(digest(str(key).encode())[:8],16)%len(names)]
             for key,names in usage.items()}
    kept = [g for g in games if owner[root(g["seed"])]==g["split"]]
    excluded["overlappingSeed"] = len(games)-len(kept)
    dev = {g["family"] for g in kept if g["split"] in ("train","validation")}
    final = [g for g in kept if g["split"]!="opponents" or g["family"] not in dev]
    excluded["externalOpeningInDevelopment"] = len(kept)-len(final)
    for key in ("train","validation","openings","opponents"):
        group = [g for g in final if g["split"]==key]
        print(key, len(group), len({g["family"] for g in group}), Counter(g["opponent"] for g in group))
        assert len(group)>=12
    MANIFEST.write_text(json.dumps(dict(games=final, exclusions=excluded, oldDevelopmentFamilies=len(old_families)),indent=1))
    sources = list(Path("benchmarks/v6_simulated_belief").glob("*.py"))
    sources += [Path(f) for f in (OLD, str(MANIFEST),"research/selfplay/private.py","research/selfplay/joint_belief.py",
                "research/selfplay/sighting_belief.py","research/belief_runtime.py","research/belief_runtime_v2.py",
                "research/belief_runtime_raw.py","benchmarks/v6_learned_root_prior/server.py","vendor/mit-starter/uniform_random.py",
                "vendor/mit-starter/referee.py","benchmarks/compute_slot.py","scripts/remote_worker.py")]
    plan = dict(id=STUDY, output="results/"+STUDY, manifest=str(MANIFEST), old=OLD, seeds=[2248203101,2248203102],
                epochs=14, draws=128, batch=192,workers=8,validation="lowest hidden-square Brier per seed; average both forecasts",
                testPlies=[8,24,40,64,96,128], trainEveryPlies=4, maxTrainPly=160,
                metrics="game-balanced multiclass hidden-square Brier, unbiased for ancestral sampling; occupied square class accuracy; hidden king top1; per-opponent and phase",
                interval="paired opening-cluster percentile bootstrap, 4000 resamples",
                gate="lower 95% bound of old minus new Brier >0 on each panel; occupied and king accuracy must not decrease in point estimate on either",
                stopping="fixed 14 epochs each, validation-only selection, evaluate the locked ensemble on both test panels once; no games",
                hashes={str(p):digest(p.read_bytes()) for p in sources})
    Path("benchmarks/plans",STUDY+".json").write_text(json.dumps(plan,indent=2)+"\n")


if __name__ == "__main__":
    main()
