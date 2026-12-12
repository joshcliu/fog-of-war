"""Fresh clocked v6 decision forks for the value of a new private sighting."""
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
from pathlib import Path
import random
import shutil
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_forced_pairs import build, family
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_scouting_plans.decision import compile_helper, decide


def read(path):
    return json.loads(path.read_bytes())


def case(plan, spec, dest):
    fixed = spec["stage"] == "qualification"
    seed = spec["prefixSeeds"][0]
    side = spec["side"]
    out = ROOT / plan["output"]
    with ExitStack() as scope:
        seats = family.seats_for(plan,spec,seed,scope,fixed)
        selected, origin = family.choose_origin(plan,spec,seed,seats,fixed)
        shared.save(dest/"origin.json",origin)
        result = dict(spec=spec, origin=origin, enrolled=selected is not None, pairs=[], shared=0, informed=0)
        if not selected:
            if fixed or origin.get("reason")=="prefix forfeit":
                raise RuntimeError(f"unusable qualification or failed prefix: {origin}")
            return result
        game,row = selected
        live.log_game(dest,"prefix",game,{"result":"*","reason":"private decision"})
        bank = game.clocks[side]
        begin = time.monotonic()
        roots = family.lab(seats[side].workers[0],"LABROOTS")["roots"]
        if len(roots)!=row["rootWorlds"]:
            raise ValueError("private root count differs from native search")
        decision = decide(roots,row,out/"planner",ROOT/plan["stockfish"],begin+min(2.,max(0.,bank-.1)))
        elapsed = time.monotonic()-begin
        game.clocks[side] -= elapsed
        if game.clocks[side] <= 0:
            raise RuntimeError("planner exhausted moving clock")
        shared.save(dest/"decision.json",dict(row=row,bankBefore=bank,charged=elapsed,
                    clocksAfter=game.clocks.copy(),weightedSearchRoots=roots,**decision))
        result.update(status=decision["status"],shared=decision["shared"],informed=decision["informed"],
                      elapsed=elapsed)
        if fixed and decision["status"]!="complete":
            raise RuntimeError("qualification planner did not finish")
        if fixed or spec["stage"]=="control" or result["shared"] or result["informed"]:
            result["pairs"] = family.experiment(spec,plan,seats,game,row,dest,fixed)
        result["ok"] = True
        return result


def grade(rows):
    pilot = [r for r in rows if r["spec"]["stage"]=="pilot"]
    control = [r for r in rows if r["spec"]["stage"]=="control" and r["enrolled"]]
    assert len(pilot)==64 and len(rows)==72
    errors, seen = [], Counter()
    clusters = defaultdict(list)
    changed = set()
    def pair_score(r):
        side = r["spec"]["side"]
        scores = []
        for pair in r["pairs"]:
            for tag, result in pair.items():
                if result["failedSide"]:
                    errors.append(dict(id=r["spec"]["id"],arm=tag,**result))
            scores.append([points(pair[t],side) for t in ("a","b")])
        assert len(scores)==2
        return scores
    deltas = []
    for r in control:
        deltas.append(statistics.mean(b-a for a,b in pair_score(r)))
    observed = abs(sum(deltas))
    extreme = sum(abs(sum(d if mask & 1<<i else -d for i,d in enumerate(deltas))) >= observed
                  for mask in range(1<<len(deltas)))
    calibration_p = extreme / (1<<len(deltas))
    terminal = Counter()
    for r in pilot:
        key = r["origin"].get("opening",r["spec"]["id"])
        seen[r.get("status",r["origin"].get("reason","unknown"))] += 1
        adaptive, blind = r["informed"], r["shared"]
        gain = 0.
        if r["pairs"]:
            assert r["enrolled"] and (adaptive or blind)
            scores = pair_score(r)
            gain = statistics.mean(b-a for a,b in scores)
            for pair in scores:
                for label,idx in (("native",0),("informed",adaptive),("shared",blind)):
                    terminal[label] += pair[idx]
        if adaptive!=blind:
            changed.add(key)
        clusters[key].append(((adaptive-blind)*gain,adaptive*gain))
    groups = list(clusters.values())
    rng = random.Random(2293200810)
    def means(groups):
        pairs = [pair for group in groups for pair in group]
        return [sum(p[i] for p in pairs)/len(pairs) for i in (0,1)]
    gain = means(groups)
    boot = [means(rng.choices(groups,k=len(groups))) for _ in range(8000)]
    intervals = [[sorted(b[i] for b in boot)[j] for j in (199,7799)] for i in (0,1)]
    qualified = (not errors and len(control)>=6 and calibration_p>=.05 and len(changed)>=8
                 and min(gain)>=.04 and min(row[0] for row in intervals)>0)
    return dict(fixtures=len(pilot),enrollmentStatus=seen,openingsWithDifferentChoice=len(changed),
                enrolled=sum(r["enrolled"] for r in pilot),controlEnrolled=len(control),
                controlP=calibration_p,branchPairs=sum(len(r["pairs"]) for r in pilot),
                pointsOnPlayedPairs=terminal,gainVsShared=gain[0],gainVsNative=gain[1],
                paired95VsShared=intervals[0],paired95VsNative=intervals[1],forfeits=errors,qualified=qualified)


def run(plan,path):
    pins = plan["hashes"] | plan["remoteHashes"]
    for name,digest in pins.items():
        if shared.sha(ROOT/name)!=digest:
            raise RuntimeError(f"changed input: {name}")
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    build.build(out)
    compile_helper(out/"sources",out/"planner")
    shared.save(out/"build.json",{f:shared.sha(out/f) for f in ("brain","planner")})
    allocation = shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes = shared.bounded.LANES = allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    def worker(spec,lane):
        dest = out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        log = shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,
                                        timeout=plan["familyWallSeconds"])
        if log["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1500:])
        return dict(read(dest/"result.json"),ok=True)
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)
    for stage in ("qualification","slots"):
        rows = shared.schedule(plan[stage],lanes,worker,publish)
        if len(rows)!=len(plan[stage]) or any(not r["ok"] for r in rows):
            raise RuntimeError(f"{stage} failed: inspect worker logs")
        if stage=="qualification":
            shared.save(out/"qualification.json",rows)
        else:
            result = grade(rows)
            if any(shared.sha(ROOT/name)!=digest for name,digest in pins.items()):
                raise RuntimeError("an input changed during the forks")
            shared.save(out/"result.json",result)
            print(json.dumps(result),flush=True)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    protocol=read(path)
    if len(sys.argv)==3:
        dest=Path(sys.argv[2])
        shared.save(dest/"result.json",case(protocol,read(dest/"spec.json"),dest))
    else:
        with compute_slot(protocol["id"]):
            run(protocol,path)
