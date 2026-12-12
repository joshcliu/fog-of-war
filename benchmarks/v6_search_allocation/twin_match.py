"""Compare which opponent replies to expand under equal search opportunities."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve.ablation import command as release_command
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_search_allocation import build_twins
from benchmarks.v6_search_allocation.twin_study import wrapper
from benchmarks.v6_misty_transfers import isolation
from benchmarks.misty_rules_baselines import turn_isolation


def schedule(plan, stage):
    first = plan["safetySeed"] if stage == "safety" else plan["firstSeed"]
    count = 1 if stage == "safety" else plan["pairs"]
    return [dict(id=f"{a}-{b}-{seed}-{color}", stage=stage, arm=a, opponent=b, seed=seed, color=color)
            for a,b in plan["cells"] for seed in range(first,first+count) for color in population.SIDES]


def command(plan, arm, seed, log, rounds=0):
    if arm in ("reserve", "frozen"):
        return release_command(plan,arm,seed,log,rounds)
    if arm not in ("same","blind","off"):
        raise ValueError(arm)
    return ["env","-u","FOW_RESEARCH_TWIN_AUDIT","FOW_RESEARCH_TWIN_REPLIES="+arm,
            *release_command(plan,"candidate",seed,log,rounds)]


def telemetry(mode, rows):
    published = sum(int(r.get("twinPublished",0)) for r in rows)
    hidden = sum(int(r.get("twinHiddenPublished",0)) for r in rows)
    assert 0 <= hidden <= published and (mode != "same" or hidden == published)
    assert mode in ("same","blind") or not any("twinAttempts" in r for r in rows)
    return dict(completed=published, sameView=hidden, activeTurns=sum(r.get("twinPublished",0)>0 for r in rows))


def linux_game(plan, dest):
    spec = json.loads((dest/"spec.json").read_text())
    with patch.object(turn_isolation, "owned_snapshot", isolation.snapshot), \
         patch.object(turn_isolation, "GroupControl", isolation.PreserveStops), \
         patch.object(population, "command", command):
        population.play(plan,dest)
    result = json.loads((dest/"score.json").read_text())
    receipt = json.loads((dest/"receipt.json").read_text())
    seat = population.SIDES.index(spec["color"])
    stats = {}
    for i,(side,argv) in enumerate(zip(population.SIDES,receipt["commands"],strict=True)):
        mode = spec["arm"] if i == seat else spec["opponent"]
        if mode not in ("off","same","blind"):
            continue
        assert "FOW_RESEARCH_TWIN_REPLIES="+mode in argv and argv[argv.index("--brain")+1]==str(ROOT/plan["output"]/"brain")
        logfile = dest/(side+".jsonl.gz")
        if not logfile.is_file() and result["failedSide"]:
            stats[side] = {"missing":True}
        else:
            with gzip.open(logfile,"rt") as stream:
                stats[side] = telemetry(mode,[json.loads(line) for line in stream])
    result["work"] = stats
    shared.save(dest/"score.json",result)


def local_game(plan, out, spec, wrappers):
    dest = out/spec["id"]
    dest.mkdir()
    focal = population.SIDES.index(spec["color"])
    game = live.Game()
    with ExitStack() as scope:
        seats = []
        for i in (0,1):
            arm = spec["arm"] if i==focal else spec["opponent"]
            args = SimpleNamespace(brain=str(wrappers[arm]),role="candidate",seed=spec["seed"]+1000000*(i!=focal),
                                   engine=str(ROOT/plan["stockfish"]),rounds=plan["rounds"],laboratory=False,metrics=None)
            seat = live.Seat(live.CONTROL,args,("w","b")[i])
            scope.callback(seat.close)
            seats.append(seat)
        outcome = live.play(game,seats)
    live.log_game(dest,"game",game,outcome)
    audit_frames(dict(frames=game.frames,**outcome),800)
    work = {side:telemetry(spec["arm"] if i==focal else spec["opponent"],game.trace[i::2]) for i,side in enumerate(population.SIDES)}
    result = dict(**spec,ok=True,points=points(outcome,focal),reason=outcome["reason"],failedSide=outcome["failedSide"],work=work)
    shared.save(dest/"score.json",result)
    return result


def summarize(plan, rows):
    expected = schedule(plan,"match")
    lookup = {r["id"]:r for r in rows}
    assert len(rows)==len(lookup)==len(expected) and all(x["id"] in lookup for x in expected)
    panels = {}
    for a,b in plan["cells"]:
        cell = [lookup[s["id"]] for s in expected if s["arm"]==a and s["opponent"]==b]
        per_pair = [sum(r["points"] for r in cell if r["seed"]==seed)/2
                    for seed in range(plan["firstSeed"],plan["firstSeed"]+plan["pairs"])]
        rng = random.Random(plan["firstSeed"])
        bootstrap = sorted(sum(rng.choices(per_pair,k=len(per_pair)))/len(per_pair) for _ in range(5000))
        panels[a+"/"+b] = dict(points=sum(r["points"] for r in cell), games=len(cell),
            wdl=[sum(r["points"]==v for r in cell) for v in (1,.5,0)],paired95=[bootstrap[124],bootstrap[4874]],
            activeGames=sum(r["work"].get(r["color"],{}).get("activeTurns",0)>0 for r in cell),
            ownForfeits=sum(r["failedSide"]==r["color"] for r in cell),forfeits=sum(bool(r["failedSide"]) for r in cell))
    report = dict(panels=panels, games=len(rows))
    if plan["platform"]=="sketch5":
        clean=all(p["forfeits"]==0 for p in panels.values())
        direct=all(panels["same/"+b]["points"]>=15 for b in ("reserve","blind"))
        population_gain=panels["same/frozen"]["points"]-panels["off/frozen"]["points"]
        report.update(eligibleForFreshConfirmation=clean and direct and population_gain>0 and
                      all(panels["same/"+b]["activeGames"]>=12 for b in ("reserve","blind","frozen")),
                      matchedV5PointGain=population_gain)
    return report


def run(path,plan):
    for name,pin in {**plan["hashes"],**plan.get("remoteHashes",{})}.items():
        if shared.sha(ROOT/name)!=pin:
            raise ValueError("Changed input "+name)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    if plan["platform"]=="mac":
        wrappers={m:wrapper(out,m,ROOT/plan["brain"]) for m in ("off","blind","same")}
        wrappers["reserve"]=ROOT/plan["native"]
        tasks=schedule(plan,"match")
        random.Random(plan["firstSeed"]).shuffle(tasks)
        with ThreadPoolExecutor(max_workers=plan["workers"]) as pool:
            rows=list(pool.map(lambda spec:local_game(plan,out,spec,wrappers),tasks))
        shared.save(out/"summary.json",summarize(plan,rows))
        return
    binary=build_twins.build(ROOT/plan["base"],out)
    shared.save(out/"build.json",dict(binary=shared.sha(binary),sources={f.name:shared.sha(f) for f in (out/"sources").iterdir()}))
    # Exercise the Linux release through its public game protocol before timing.
    comparator=[sys.executable,str(ROOT/"vendor/mit-starter/baseline.py"),"--seed","483"]
    from benchmarks.v5_deadline_reserve.contracts import run as deadline_contract
    parity={}
    for mode in ("reserve","off"):
        log=out/(mode+".jsonl")
        g=population.referee.run_match(command(plan,mode,plan["safetySeed"],log,4),comparator,max_plies=12)
        assert not g.get("failedSide")
        parity[mode]=[{k:r[k] for k in ("move","strategy","positions","iterations","expansions","rootWorlds")}
                      for line in log.read_text().splitlines() for r in [json.loads(line)]]
    assert len(parity["off"])>=3 and parity["off"]==parity["reserve"]
    shared.save(out/"qualification.json",dict(turns=len(parity["off"]),deadline=deadline_contract(binary,ROOT/plan["stockfish"])))
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot):
        shared.save(out/"isolation-contract.json",isolation.contract())
    allocation=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    def worker(spec,lane):
        dest=out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True)
        shared.save(dest/"spec.json",spec)
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=3600)
        if rec["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1400:])
        return json.loads((dest/"score.json").read_text())
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)
    for stage in ("safety","match"):
        tasks=schedule(plan,stage)
        random.Random(plan["firstSeed"]+int(stage=="match")).shuffle(tasks)
        rows=shared.schedule(tasks,allocation["lanes"],worker,publish)
        assert len(rows)==len(tasks) and all(r["ok"] for r in rows)
        if stage=="safety":
            passed=all(not r["failedSide"] for r in rows)
            shared.save(out/"safety.json",dict(passed=passed,games=len(rows)))
            if not passed:
                raise RuntimeError("Short safety game forfeit")
        else:
            shared.save(out/"summary.json",summarize(plan,rows))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_bytes())
    if len(sys.argv)==3:
        linux_game(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            run(path,plan)
