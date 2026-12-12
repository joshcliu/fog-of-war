"""Freeze the prescribed first outcome-trained seed against three Linux search opponents."""
from datetime import datetime,timezone
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha


def main():
    name="sketch5-terminal-plan-anchors-2026-11-16-v1"
    fit=read(ROOT/"benchmarks/plans/terminal-plan-selfplay-2026-11-16-v1.json")
    out=ROOT/fit["output"]
    report=read(out/"review.json")
    assert report["earnedNativeBenchmark"] and report["wireParity"]["completeMoveParity"]
    base=read(ROOT/"benchmarks/plans/sketch5-plan-execution-returns-2026-11-16-v1.json")
    old=read(ROOT/"benchmarks/plans/sketch5-private-policy-anchors-2026-11-15-v1.json")
    first=str(fit["seeds"][0]);candidate=str((out/first/"player.json").relative_to(ROOT))
    assert sha(ROOT/candidate)==report["training"][0]["sha256"]
    p={k:base[k] for k in ("payload","python","nativePython","rosterPlan","resources")}
    games=[]
    models=dict(imitation=fit["initial"],reward=candidate)
    for pair in range(12):
        for op,opp in enumerate(("release","misty-resolve","auxiliary")):
            seed=171810100+3*pair+op
            for model in models:
                for white in (False,True):
                    games.append(dict(id=f"{model}-{opp}-{seed}-"+("white" if white else "black"),
                                      seed=seed,pair=pair,white=white,model=model,opponent=opp))
    random.Random(171810055).shuffle(games)
    first_games=[next(g for g in games if g["opponent"]==opp and g["model"]==model) for opp,model in
                 (("release","reward"),("misty-resolve","imitation"),("auxiliary","reward"))]
    games=first_games+[g for g in games if g not in first_games]
    p.update(id=name,output="results/"+name,runner="benchmarks/plan_returns/native_benchmark.py",
             status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),models=models,games=games,
             encoder=fit["encoder"],hypothesis="Train private move rankings throughout complete self-play games on terminal points, then test whether gains over a frozen behavioral initialization transfer to normal-clock games against entirely independent strong search engines. Weight seed one was specified before local evaluation.",
             design="24 games per model per defending population member, matched seed and reversed colors. The first three normal-clock starts qualify each opponent and count once. Replay every private decision with the pinned weights. Verify native metrics, both views, move legality, isolation, clock accounting and provenance. The source lock defers dispatch until the current native terminal-return experiment releases it.",
             gate="Require >=15/24 against each of frozen Fogitos, Misty Resolve and Auxiliary Recovery and more points than the matched initialization on each with zero failures. Report paired uncertainty, count forfeits, stop for infrastructure or integrity failures. A passing screen only qualifies a fresh confirmation. No external submission.",
             resourcesNote="Use existing Linux compute/source locks and up to 32 independent two-core/four-thread lanes, selected by live available memory, startup limited to two at once. No GPU needed. 180+2, 1536-ply cap, stop on censoring.")
    files=set(k for k in base["hashes"] if k.startswith(("benchmarks/","scripts/","vendor/","research/")) and k not in ("benchmarks/plan_returns/register.py","benchmarks/plan_returns/study.py"))
    files.update([p["encoder"],candidate,fit["initial"],"benchmarks/plans/terminal-plan-selfplay-2026-11-16-v1.json",
                  str((out/"review.json").relative_to(ROOT)),"benchmarks/plan_returns/terminal_player.py","research/terminal_plan_player.py",
                  "benchmarks/plan_returns/native_benchmark.py",str(Path(__file__).resolve().relative_to(ROOT)),
                  "benchmarks/misty_rules_baselines/turn_isolation.py","benchmarks/misty_soft_selection/startup_contract.py",
                  "benchmarks/misty_capacity_early/terminal_review.py"])
    p["hashes"]={k:sha(ROOT/k) for k in sorted(files)}
    p["remoteHashes"]={k:v for k,v in base["remoteHashes"].items() if k.endswith("manifest.json")}
    p["remoteHashes"].update({k:v for k,v in old["remoteHashes"].items() if k.startswith("results/sketch5-aux-recovery-")})
    save(ROOT/"benchmarks/plans"/(name+".json"),p)
    print(name,len(games))


if __name__=="__main__":main()
