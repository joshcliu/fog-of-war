"""Register the extra-information ablation before observing its forecast errors."""
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from benchmarks.v6_simulated_belief.register import family, moves

OLD = "sketch5-v6-sim-belief-2026-11-21-v1"
STUDY = "sketch5-v6-temporal-belief-2026-11-21-v1"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    plan_path = Path("benchmarks/plans",OLD+".json")
    base = json.loads(plan_path.read_text())
    previous = json.loads(Path(base["manifest"]).read_text())["games"]
    old_openings = {g["family"] for g in previous}
    old_seeds = {s for g in previous for s in g["botSeeds"]}
    trials = []
    seen_lines = set()
    archives = ("misty-transfers","survival-replication","packed-reserve-games",
                "belief-parallel-playing","phase-clock-matrix","terminal-opening-search")
    for study in archives:
        for p in sorted(Path("results").glob(f"sketch5-v6-{study}-*/match/*/replay.json.gz")):
            spec=json.loads(p.with_name("spec.json").read_text())
            opp=spec.get("opponent")
            if opp=="adaptive":
                split="opponents"
                seats=[spec["color"]]
            elif study in ("belief-parallel-playing","phase-clock-matrix","terminal-opening-search"):
                split="openings"
                seats=["white","black"]
            else:
                continue
            seeds={spec[k] for k in ("seed","blackSeed","whiteSeed") if k in spec}
            uci=moves(json.loads(gzip.decompress(p.read_bytes()))["frames"])
            if len(uci)<=9 or not all(isinstance(m,str) for m in uci):
                continue
            opening=family(uci)
            line=tuple(uci)
            if opening in old_openings or seeds&old_seeds or line in seen_lines:
                continue
            seen_lines.add(line)
            trials.append(dict(path=str(p),sha256=sha(p),split=split,seats=seats,
                               family=opening,seeds=sorted(seeds),opponent=opp if split=="opponents" else "v6-family"))
    path=Path("results/local-v6-temporal-belief-panel-2026-11-21-v1.json")
    path.write_text(json.dumps(trials,indent=1))
    print(Counter(x["split"] for x in trials))
    assert all(len({g["family"] for g in trials if g["split"]==k})>=8 for k in ("openings","opponents"))
    locked=Path(base["output"])/"locked.json"
    hashes={**base["hashes"],str(plan_path):sha(plan_path),str(path):sha(path),str(locked):sha(locked)}
    for m in json.loads(locked.read_text()):
        weight=locked.parent/m["weights"]
        assert sha(weight)==m["sha256"]
        hashes[str(weight)]=sha(weight)
    for p in Path(__file__).parent.glob("*.py"):
        rel=p.resolve().relative_to(Path.cwd())
        hashes[str(rel)]=sha(p)
    out=dict(id=STUDY,output="results/"+STUDY,parentPlan=str(plan_path),frozen=str(locked),
        manifest=str(path),hashes=hashes,seeds=[2248211501,2248211502],epochs=8,batch=192,
        testPlies=base["testPlies"],workers=8,
        hypothesis="Recent ordered private observations add evidence lost when collapsing the history to sightings and ages.",
        design="Same two-seed network, initialization, batch order, epochs, private-history summary, validation selection and loss. Real last eight views versus eight copies of the current view. Also score locked original ensemble.",
        data="Original training and validation only for fitting and epoch selection. Test only on separately archived games excluding every opening family and game seed in the full original manifest. Adaptive held out of training, focal player's private view only.",
        rule="Advance offline only if temporal Brier beats both matched control and incumbent ensemble in both fresh panels with lower paired 95% opening-bootstrap bound above zero; occupied-square and hidden-king exact accuracy must not regress versus incumbent on either. Otherwise stop. No gameplay.",
        resources="Sketch5 CUDA GPU under parent compute and source locks; 8 encoding workers and 2 seeds per arm; 8 epochs fixed; no additional tuning after scoring.")
    Path("benchmarks/plans",STUDY+".json").write_text(json.dumps(out,indent=2)+"\n")


if __name__=="__main__":
    main()
