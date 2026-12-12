"""Seal independently traced emergencies and their private candidate moves before branch play."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.symbolic_history.standby_audit import play
from benchmarks.submission_composition.study import read, save, sha

HERE = Path(__file__).resolve().parent
SOURCES = [
    ("sketch5-wide-refine-confirm-2026-11-17-v1", "wide/population-*/game", 100),
    ("sketch5-fast-material-games-2026-11-18-v1", "memory/population-frozen-*/game", 24),
    ("sketch5-early-solve-games-2026-11-18-v1", "memory/population-frozen-*/game", 24),
]


def register():
    design = read(HERE/"returns_design.json")
    study = design["id"]
    discovery = "results/local-symbolic-standby-origins-2026-11-18-v1"
    dest = ROOT/discovery
    dest.mkdir(exist_ok=False)
    source = ROOT/"results/local-symbolic-standby-2026-11-18-v1"
    assert read(source/"review.json")["passed"]
    index = read(ROOT/"results/local-private-piece-survival-2026-11-18-v1/games.json")
    prior_games = {r["game"]+"/replay.json" for r in index}
    prior_seeds = {r["seed"] for r in index}
    for r in read(source/"historical-choices.json"):
        prior_games.add(r["path"])
        if r["group"] == "linux":
            prior_seeds.add(int(Path(r["path"]).parents[1].name.split("-")[-2]))
    binpath = ROOT/"results/local-symbolic-single-mover-2026-11-18-v1/domains.so"
    for name, value in read(source/"pins.json").items():
        assert sha(ROOT/name) == value, name
    panel = defaultdict(dict)
    details, inventory_pins = {}, {}
    counts = Counter()
    for label, pattern, expected in SOURCES:
        games = sorted((ROOT/"results"/label).glob(pattern))
        assert len(games) == expected, (label, len(games))
        for game in games:
            spec = read(game/"spec.json")
            path = str((game/"replay.json").relative_to(ROOT))
            if path in prior_games or spec["seed"] in prior_seeds:
                counts["overlappingGamesExcluded"] += 1
                continue
            assert read(game/"opponent.launch.json")["candidate"] == "Fogitos v5 — combined correctness repair"
            assert read(game/"audit.json")["passed"]
            side = "white" if spec["color"] == "black" else "black"
            frames = read(game/"replay.json")["frames"]
            assert frames[0]["clocks"] == [180., 180.]
            for f in ("replay.json","opponent.jsonl","opponent.launch.json","spec.json","audit.json"):
                inventory_pins[str((game/f).relative_to(ROOT))] = sha(game/f)
            rows = [json.loads(line) for line in (game/"opponent.jsonl").read_text().splitlines()]
            turns = list(range(int(side=="black"),len(frames)-1,2))
            assert [r["ply"] for r in rows] == turns
            for r in rows:
                assert r["move"] == frames[r["ply"]+1]["move"]
                if r["source"] == "emergency":
                    panel[path,side][r["ply"]] = dict(group="independent")
                    counts["emergencyTurns"] += 1
            details[path] = dict(seed=spec["seed"], opening=" ".join(f["move"] for f in frames[1:9]), side=side)
            counts["eligibleGames"] += 1
    sealed = play(panel,binpath)
    save(dest/"choices.json",sealed)
    save(dest/"inventory-pins.json",inventory_pins)
    origins, seeds, openings = [], set(), set()
    for r in sorted(sealed,key=lambda row:(row["ply"],row["path"])):
        if len(set(r["picks"].values())) == 1: continue
        meta = details[r["path"]]
        if meta["seed"] in seeds or meta["opening"] in openings: continue
        seeds.add(meta["seed"]); openings.add(meta["opening"])
        origins.append(r)
    colors = dict(Counter(r["color"] for r in origins))
    passed = len(origins) >= 6 and len(colors) == 2
    save(dest/"enrollment.json",dict(counts=counts,disagreements=sum(len(set(r["picks"].values()))>1 for r in sealed),
                                    selected=len(origins),colors=colors,passed=passed))
    print(read(dest/"enrollment.json"), flush=True)
    if not passed:return
    template = read(ROOT/"benchmarks/plans/sketch5-twin-action-advantages-2026-11-18-v1.json")
    plan = {k:template[k] for k in ("payload","rosterPlan","nativePython","python","maxSuffixPlies","branchWallSeconds",
                                    "wallSeconds","resourceProfile","resources","gpus","opponents")}
    plan.update(id=study,output="results/"+study,discovery=discovery,design=design,seedBase=design["seedBase"],
                repeats=design["repeats"],runner="benchmarks/symbolic_history/returns.py")
    pins = {k:v for k,v in template["hashes"].items() if k.startswith(("benchmarks/branch_iteration/audit_planner",
            "benchmarks/branch_iteration/planner_returns","benchmarks/correction_returns/","benchmarks/continuation_value/",
            "benchmarks/continual_search/startup_admission","benchmarks/guard_monotonic_games/","benchmarks/misty_issue_combination/",
            "benchmarks/misty_validation/","benchmarks/opponent_portfolio/","benchmarks/compute_slot","benchmarks/submission_composition/",
            "benchmarks/search_corrections/","scripts/")) or k==plan["rosterPlan"]}
    remote = {k:v for k,v in template["remoteHashes"].items() if k.startswith(plan["payload"]+"/") or "installation-manifest" in k}
    cases, jobs = {}, []
    for i,r in enumerate(origins):
        frames = read(ROOT/r["path"])["frames"]
        p = r["ply"]
        def elapsed(j):
            return frames[j]["clocks"][j%2]+2.-frames[j+1]["clocks"][j%2]
        prefix = [dict(move=frames[j+1]["move"],elapsed=elapsed(j)) for j in range(p)]
        ident = f"decision-{i:03d}"
        folder = dest/ident
        save(folder/"prefix.json",prefix)
        for seat,side in enumerate(("white","black")):
            save(folder/(side+"-private.json"),dict(side=side,observations=[f[side] for f in frames[:p+1]],
                 ownMoves={str(j):prefix[j]["move"] for j in range(seat,p,2)},clock=frames[p]["clocks"][seat]))
        actions = list(dict.fromkeys(r["picks"].values()))
        meta = details[r["path"]]
        case = dict(index=i,id=ident,side=r["color"],ply=p,originSeed=meta["seed"],opening=meta["opening"],
                    origin=r["path"],rootSeconds=elapsed(p)+.020,actions=actions,picks=r["picks"])
        _,_,clocks,_=position(plan,case)
        assert 0 <= case["rootSeconds"] < clocks[int(case["side"]=="black")]
        cases[str(i)] = case
        for rep in range(plan["repeats"]):
            for o,opp in enumerate(plan["opponents"]):
                for a in range(len(actions)):
                    jobs.append(dict(parent=i,repeat=rep,opponent=opp,action=a,seed=design["seedBase"]+64*i+4*rep+2*o))
    random.Random(design["seedBase"]-1).shuffle(jobs)
    for i,j in enumerate(jobs):j["index"]=i
    pin_files=[HERE/s for s in ("returns.py","register_returns.py","returns_design.json","standby_audit.py","policy.py","domains.cpp")]
    pin_files += [ROOT/"benchmarks/full_belief/twin_remainder.py",ROOT/"benchmarks/misty_resilience/emergency.py",
                  ROOT/"benchmarks/emergency_standby/policy.py",ROOT/"native/belief.cpp",*dest.rglob("*.json")]
    for p in pin_files:pins[str(p.relative_to(ROOT))]=sha(p)
    for k,v in pins.items():assert sha(ROOT/k)==v,k
    plan.update(cases=cases,jobs=jobs,hashes=pins,remoteHashes=remote,
                pilots=[j["index"] for j in jobs if j["parent"]==j["repeat"]==0])
    save(ROOT/"benchmarks/plans"/(study+".json"),plan)
    print(len(cases),len(jobs),flush=True)


if __name__=="__main__":
    with compute_slot("seal private symbolic emergency interventions"):register()
