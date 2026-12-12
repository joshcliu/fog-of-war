"""Register an untouched whole-game factorial after the distillation checkpoint qualifies."""
from datetime import datetime,timezone
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def main():
    previous = read(ROOT/"results/sketch5-apprentice-world-search-2026-11-16-v1/protocol.json")
    local = Path("results/local-on-policy-search-distillation-2026-11-16-v1")
    report = read(ROOT/local/"review.json")
    ident = read(ROOT/local/"frozen.json")
    assert report["qualifiedForFreshGames"] and report["groups"]>=8
    model = str(local/"mixed.pt")
    assert sha(ROOT/model)==ident["checkpoints"]["mixed"]["sha256"]
    wire_path = "results/local-on-policy-distilled-wire-2026-11-16-v1/review.json"
    wire = read(ROOT/wire_path)
    assert wire["passed"] and wire["weightsSha256"] == sha(ROOT/model)
    assert len(wire["wireGames"]) == 2 and wire["helperChecks"] == 8
    output = "sketch5-on-policy-distilled-games-2026-11-16-v1"
    planfile = ROOT/"benchmarks/plans"/(output+".json")
    assert not planfile.exists()
    source = "benchmarks/plan_returns/distilled_search_games.py"
    p = {k:previous[k] for k in ("python","nativePython","payload","rosterPlan","resources")}
    p.update(id=output,output="results/"+output,runner=source,seedBase=207116501,
             registeredAt=datetime.now(timezone.utc).isoformat(),
             models=dict(mixed=model,old=previous["weights"]),
             hypothesis="Teaching a private policy from the native solver distribution on states its predecessor actually visited improves whole games. Cross old vs distilled weights and presence vs absence of the identical online four-board planner. Frozen release is the fifth control. The paired terminal branch labels are excluded from fitting these networks.",
             evaluation="12 fresh color-swapped seeds per arm against release and historical auxiliary recovery. The auxiliary search policy supplied no targets or actions to the 48-game distillation set; its games occur in the offline imitation audit and it is a previously known opponent. Only mixed-search can advance. Require at least 15/24 against each defender and a higher score than native and old-search against each, with clean audits and no forfeits. Other arms estimate main effects and interaction. Failure stops; a pass requires fresh confirmation, independent replication and a further withheld opponent. No upload.",
             resourcesNote="Up to 32 disjoint two-physical-core lanes with two simultaneous startups, per-process-tree RSS checks, normal 180+2 clocks and no off-turn play. Four full-clock interface pilots count once, then remaining 236. Count every failure, stop new launches on integrity errors; never replace failed seeds.")
    files = {k for k in previous["hashes"] if k.startswith(("research/","benchmarks/","scripts/","vendor/"))}
    files.update([source,str(Path(__file__).resolve().relative_to(ROOT)),model,
                  str(local/"frozen.json"),str(local/"review.json"),"benchmarks/plans/on-policy-search-distillation-2026-11-16-v1.json",
                  "benchmarks/plan_returns/on_policy_distillation.py",
                  "benchmarks/plan_returns/distilled_wire.py",wire_path])
    p["hashes"] = {name:sha(ROOT/name) for name in sorted(files)}
    p["remoteHashes"] = previous["remoteHashes"]
    assert sha(ROOT/p["models"]["old"])==p["remoteHashes"][p["models"]["old"]]==ident["original"]
    arms = {"old-alone":("old","learner"),"mixed-alone":("mixed","learner"),
            "old-search":("old","world-search"),"mixed-search":("mixed","world-search"),"native":("old","release")}
    games = []
    for i in range(12):
        for opp in ("release","auxiliary"):
            for arm,(gen,model_type) in arms.items():
                for white in (True,False):
                    seed = p["seedBase"]+i
                    game_id = f"{arm}-vs-{opp}-{seed}-"+("white" if white else "black")
                    games.append(dict(id=game_id,model=model_type,arm=arm,generation=gen,opponent=opp,pair=i,white=white,seed=seed))
    random.Random(p["seedBase"]+13).shuffle(games)
    specs = [("mixed-search","release",True),("mixed-search","auxiliary",False),
             ("mixed-alone","auxiliary",True),("mixed-alone","release",False)]
    pilots = [next(g for g in games if (g["arm"],g["opponent"],g["white"])==spec and g["pair"]==0) for spec in specs]
    p["games"] = pilots+[g for g in games if g not in pilots]
    assert len({g["id"] for g in p["games"]})==240
    save(planfile,p)
    print("Registered 240 full games including four fixed pilots.")


if __name__=="__main__":
    with compute_slot("register frozen on-policy networks for normal-clock games"):
        main()
