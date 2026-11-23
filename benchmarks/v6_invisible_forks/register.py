"""Freeze the budget, game roster and evaluation contract before training."""
import gzip
import hashlib
import json
from pathlib import Path
from collections import Counter

ID="sketch5-v6-invisible-forks-32-2026-11-21-v1"
BASE="sketch5-v6-sim-belief-2026-11-21-v1"
SRC="results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"
HERE=Path("benchmarks/v6_invisible_forks")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def code(s):
    return hashlib.sha256(s.encode()).hexdigest()


def main():
    parent=Path("benchmarks/plans",BASE+".json")
    p=json.loads(parent.read_text())
    prev=json.loads(Path(p["manifest"]).read_text())["games"]
    other=Path("results/local-v6-temporal-belief-panel-2026-11-21-v1.json")
    prev+=json.loads(other.read_text())
    families={g["family"] for g in prev}
    seeds={s for g in prev for s in g.get("seeds",g.get("botSeeds",[]))}
    cohorts=("rc1-black-repertoire","rc1-exact-escape","rc1-fused-solver","rc1-paired-hidden-replies",
             "rc1-board-mass","v5-deadline-only","rc1-exchange-value","obscuro-roots-carry","obscuro-retention")
    rows=[]
    for cohort in cohorts:
        for path in sorted(Path("results").glob(f"sketch5-{cohort}-*/match/*/replay.json.gz")):
            spec=json.loads(path.with_name("spec.json").read_bytes())
            ids={spec[k] for k in ("seed","blackSeed","whiteSeed") if k in spec}
            if ids&seeds:
                continue
            frames=json.loads(gzip.decompress(path.read_bytes()))["frames"]
            if len(frames)<14:
                continue
            family=code(" ".join(f["move"] for f in frames[1:9]))
            if family in families:
                continue
            rows.append(dict(path=str(path),sha256=sha(path),side=spec["color"],seed=spec["seed"],
                botSeeds=sorted(ids),family=family,opponent=spec.get("opponent",cohort),cohort=cohort,
                tie=code("fork-32-v1 "+str(path))))
    # One complete game per seed group. Alternate colors using two deterministic lists.
    picked=[]
    seen=set()
    for target in range(96):
        color="white" if target%2==0 else "black"
        eligible=[r for r in rows if r["side"]==color and not set(r["botSeeds"])&seen]
        if not eligible:
            continue
        # Spread small style cohorts across the sample.
        counts=Counter(r["opponent"] for r in picked)
        r=min(eligible,key=lambda g:(counts[g["opponent"]],g["tie"]))
        picked.append(r)
        seen.update(r["botSeeds"])
    assert len(picked)>=48 and len({r["family"] for r in picked})>=24
    manifest=Path("results/local-v6-invisible-forks-roster-2026-11-21-v1.json")
    manifest.write_text(json.dumps(picked,indent=1))
    locked=Path(p["output"])/"locked.json"
    pins={**p["hashes"],str(parent):sha(parent),str(manifest):sha(manifest),str(locked):sha(locked)}
    for m in json.loads(locked.read_text()):
        dest=locked.parent/m["weights"]
        assert sha(dest)==m["sha256"]
        pins[str(dest)]=sha(dest)
    for src in [*HERE.glob("*.py"),*HERE.glob("*.cpp"),*Path(SRC).iterdir()]:
        if src.is_file():
            pins[str(src)]=sha(src)
    for name in ("research/private_rollouts.py","research/history_particles.py","research/history_particles_native.py"):
        pins[name]=sha(name)
    plan=dict(id=ID,output="results/"+ID,parentPlan=str(parent),baseline=str(locked),roster=str(manifest),
        source=SRC,shards=8,cpuSecondsPerArmPerShard=24,commonGamesPerShard=12,attempts=32,
        minAccepted=4,simulationMaxPly=150,commonSource="Prior training games supply eight opening plies only. Two independently randomized private rollout styles per self-play game. New ordinary games and common fork parents share that distribution.",
        fork="Sample a parent decision after an unchanged opponent observation. Fork 3 or 5 plies earlier. Draw hidden enemy actions from the same policy, replay known own actions, reject incompatible observations and terminal paths at every ply. Require four accepted draws and two distinct placements. Equal-weight accepted frequencies. Count all failed work.",
        compute="Identical per-shard process CPU seconds (<=2% aggregate discrepancy), including rejected paths and label assembly, plus shared parent generation and archival base. Two paired initial checkpoints, 384 AdamW steps/seed/arm, batches of 128 (64 archive/shared,64 augmentation), fixed final weights, no selection.",
        fitSteps=384,batch=128,lr=.00012,seed=2248234701,roots=32,candidates=512,rootDraws=16,
        baseClock="offline placement coverage; replay clock supplied only for native reserve recovery",
        windows=[[12,27],[28,55],[56,87],[88,111]], 
        sampling="One prehashed actor decision per phase plus one additional prehashed silent decision where available. Primary silent panel, secondary ordinary phase panel. Fresh opening and seed families excluded across both prior studies.",
        weights="Sum log predicted probabilities on hidden squares; temperature 4; 25% uniform support. Common random Gumbels select 32 distinct native states, all when smaller. Same initially uniform up-to-512 candidate boards, same seed and native filter for every arm. Compare uniform and frozen ensemble too.",
        outcomes="Primary: true hidden enemy king square represented, and fraction of actual (own action, exact immediate king-capturing reply) pairs represented by the 32 roots on positive turns. Empty pool counts zero. Also candidate support ceiling, false-positive threatened own actions, wide pools, quiet and representative turns.",
        gate="On the silent panel require positive lower paired 95% opening-cluster bootstrap bounds for both fork-minus-ordinary coverage differences, >=20 represented opening families for each primary metric. No v6 integration or game-strength claim.",
        hashes=pins)
    Path("benchmarks/plans",ID+".json").write_text(json.dumps(plan,indent=2)+"\n")
    print(len(picked),len({r["family"] for r in picked}),Counter(r["opponent"] for r in picked))


if __name__=="__main__":
    main()
