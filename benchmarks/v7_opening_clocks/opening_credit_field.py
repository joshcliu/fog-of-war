"""Play the qualified opening-time policies from matched natural positions on Linux."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model import d4_allocation_study as match_jobs
from benchmarks.greek_gift_model import repertoire_isolation as patient
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v7_opening_clocks import bank_playing as bank
from benchmarks.v7_opening_clocks import isolated_bank_study as lane_test

read, save, digest = bank.read, bank.shared.save, bank.shared.sha
ARMS = ("ordinary", "scheduled", "pressure")
COLORS = ("white", "black")


def read_allocations(rows, arm):
    """Independently reconstruct the budget from accepted private turn records."""
    used = unknown = quiet = 0
    grants, deferrals = [], []
    search, belief = 0., 0.
    for turn, row in enumerate(rows, 1):
        assert row["decision"] == turn
        complete = row["decisionSource"] == "search"
        enabled = arm != "ordinary"
        assert ("creditGranted" in row) == (enabled and complete)
        if complete:
            search += row["searchSeconds"]
            belief += row["beliefSeconds"]
        if enabled and complete:
            cost = row["beliefSeconds"]
            loop = max(.001, min(1., max(.01, (row["bank"] - cost - .5) / 2)) - row["samplerSeconds"])
            assert abs(loop - row["creditBaseLoop"]) < .0001 and row["creditPreviousQuiet"] == quiet
            given = row["creditGranted"]
            before = row["creditUsed"] - int(given)
            assert used <= before <= used + unknown
            remaining_cost = .25 + 1.1 * loop + 2.
            affordable = (5 <= turn <= 30 and before < min(12, (turn-3)//2)
                          and row["bank"] - cost - row["constructionSeconds"] - remaining_cost >= 90.
                          and row["creditHeadroom"] > remaining_cost)
            defer = affordable and arm == "pressure" and (quiet < 2 or cost > 2.)
            assert row["creditAffordable"] == affordable and row["creditWithheld"] == defer
            assert given == (affordable and not defer)
            if given:
                grants.append(turn)
            if defer:
                deferrals.append(turn)
            used, unknown = row["creditUsed"], 0
            assert used <= 12
        elif enabled and 5 <= turn <= 30 and row["decisionSource"] != "empty":
            unknown += 1
        quiet = min(2, quiet+1) if complete and row["beliefSeconds"] <= 2. else 0
    return dict(grants=grants, deferred=deferrals, measuredSearchSeconds=search, measuredBeliefSeconds=belief)


def roster(p, stage):
    safety = stage == "safety"
    first = p["safetySeed"] if safety else p["firstSeed"]
    specs = []
    for j, opponent in enumerate(p["opponents"]):
        for i in range(1 if safety else p["pairsPerOpponent"]):
            seed = first + 1000*j + i
            for color in COLORS:
                for arm in ARMS:
                    specs.append(dict(id=f"{opponent}-{seed}-{color}-{arm}", stage=stage, seed=seed,
                                      arm=arm, opponent=opponent, color=color, workers=0,
                                      whiteSeed=seed+1000000*(i%2), blackSeed=seed+1000000*(1-i%2)))
    return specs


def summarize(p, rows, stage):
    expected = {s["id"]:s for s in roster(p, stage)}
    assert len(rows) == len(expected) == len({r["id"] for r in rows})
    grouped = defaultdict(dict)
    cells = defaultdict(list)
    for r in rows:
        assert all(r[k] == v for k,v in expected[r["id"]].items())
        grouped[r["opponent"],r["seed"],r["color"]][r["arm"]] = r["points"]
        cells[r["arm"],r["opponent"]].append(r)
    table = {}
    for (arm, opponent), group in cells.items():
        table[f"{arm}-{opponent}"] = dict(
            games=len(group), points=sum(r["points"] for r in group),
            grants=sum(len(r["grants"]) for r in group), deferrals=sum(len(r["deferred"]) for r in group),
            searchSeconds=mean(r["measuredSearchSeconds"] for r in group),
            wholeTurnSecondsPerGame=mean(r["chargedSeconds"] for r in group),
            sources=dict(sum((Counter(r["sources"]) for r in group),Counter())))
    contrasts = {}
    for other in ("ordinary", "scheduled"):
        differences = defaultdict(lambda:defaultdict(list))
        for (opp,seed,_),scores in grouped.items():
            differences[opp][seed].append(scores["pressure"]-scores[other])
        assert all(len(pair)==2 for panel in differences.values() for pair in panel.values())
        panels = {opp:[mean(v) for _,v in sorted(seeds.items())] for opp,seeds in differences.items()}
        gains = {opp:mean(d) for opp,d in panels.items()}
        rng = random.Random(2473318)
        draws = sorted(mean(mean(rng.choices(panels[opp], k=len(panels[opp]))) for opp in p["opponents"])
                       for _ in range(5000))
        contrasts[other] = dict(byOpponent=gains, gain=mean(gains.values()), interval=[draws[124],draws[4874]])
    failures = [r["id"] for r in rows if r["forfeit"]]
    primary = contrasts["ordinary"]
    v7 = table["pressure-v7"]
    safety_ok = (all(table[a+"-"+o]["grants"] for o in p["opponents"] for a in ("scheduled","pressure"))
                 and any(r["deferred"] for r in rows if r["arm"]=="pressure"))
    pass_match = (primary["gain"] >= .05 and primary["interval"][0] > 0 and
                  min(primary["byOpponent"].values()) >= 0 and primary["byOpponent"]["v7"] > 0 and
                  v7["points"] > .5*v7["games"] and contrasts["scheduled"]["gain"] > 0)
    return dict(stage=stage,games=len(rows),table=table,contrasts=contrasts,forfeits=failures,
                advance=not failures and (safety_ok if stage=="safety" else pass_match))


def candidate_args(p, log, seed, mode, rounds=0):
    out = ROOT/p["output"]
    argv = match_jobs.actor(p, log, seed, out/"brain", rounds=rounds)
    argv[argv.index(str(Path(match_jobs.player.__file__)))] = str(out/"player.py")
    argv.insert(1, "FOGITOS_OPENING_CREDIT="+mode)
    return argv


def launch(p, spec, focal, seed, log):
    if focal:
        return candidate_args(p, log, seed, "off" if spec["arm"]=="ordinary" else spec["arm"])
    if spec["opponent"]=="v4":
        return [sys.executable,"-I","-S","-B",str(ROOT/".build"/p["id"]/"launch.py"),"--seed",str(seed),"--metrics",str(log)]
    if spec["opponent"]=="capture-baseline":
        return ["env","OPENING_BASELINE_LOG="+str(log),"PYTHONPATH="+str(ROOT/"vendor/mit-starter"),
                sys.executable,"-Bu",str(ROOT/p["output"]/"capture-baseline.py"),"--seed",str(seed)]
    assert spec["opponent"]=="v7"
    return match_jobs.actor(p, log, seed, ROOT/p["frozenExperiment"]/"brain")


def play(p, dest):
    original = bank.audit_game
    def audit(plan, folder, spec, table):
        row = original(plan,folder,spec,table)
        side = spec["color"]
        log = folder/(side+".jsonl.gz")
        turns = bank.traces(log) if log.exists() else []
        with gzip.open(folder/"replay.json.gz","rt") as f:
            replay = json.load(f)
        i = int(side=="black")
        moves = replay["frames"][1+i::2]
        charged = sum(replay["frames"][f["ply"]-1]["clocks"][i] + replay["timeControl"]["incrementSeconds"]
                      - f["clocks"][i] for f in moves)
        with gzip.open(folder/"isolation.json.gz","rt") as f:
            events = json.load(f)
        late = [e for e in events if "extensionSeconds" in e]
        assert len(late)==sum("controlError" in e for e in events)
        assert not any(e.get("unresolvedStop") for e in events)
        assert all(all(t["state"] in ("T","t","Z") for t in e["processes"]) for e in late)
        for k in ("addedSeconds","addedTurns","ordinaryTurns"):
            row.pop(k)    # Fields from the earlier reserve policy do not describe opening credits.
        return dict(row, **read_allocations(turns[:len(moves)],spec["arm"]), chargedSeconds=charged,
                    lateStops=len(late),missingFinal=max(0,len(moves)-len(turns)))
    with patch.object(isolation,"PreserveStops",patient.PatientStops), patch.object(bank,"launch_argv",launch), patch.object(bank,"audit_game",audit):
        bank.play(p,dest,{})


def install(p, out):
    pilot = ROOT/p["localPilot"]
    qualified = read(pilot/"result.json")
    assert qualified["qualified"] and len(qualified["scores"])==12 and not qualified["errors"]
    pins = read(pilot/"build.json")
    assert pins["archive"]==p["release"]
    source = out/"sources"
    source.mkdir()
    for name, expected in pins["sources"].items():
        origin = (pilot if name in ("brain.cpp","search.hpp","opening_credit.hpp") else ROOT/p["frozenExperiment"])/"sources"/name
        assert digest(origin)==expected,name
        shutil.copyfile(origin,source/name)
    shutil.copyfile(pilot/"player.py",out/"player.py")
    assert digest(out/"player.py")==pins["player"]
    for name,h in pins["models"].items():
        assert digest(ROOT/p["frozenExperiment"]/"model"/name)==h
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(source/"brain.cpp"),"-o",str(out/"brain")],check=True)
    misty = ROOT/".build"/p["id"]
    bank.unpack(ROOT/p["mistyArchive"],misty,p["remoteHashes"][p["mistyArchive"]])
    adapter = misty/"benchmarks/misty_deadline_contract/adapter.py"
    text = bank.replace(adapter.read_text(),"        self.own=chosen\n",'        row["decisionSource"]=row["source"]\n        self.own=chosen\n')
    compile(text,str(adapter),"exec")
    adapter.write_text(text)
    shutil.copyfile(ROOT/p["instrumentedStarter"],out/"capture-baseline.py")
    return dict(brain=digest(out/"brain"),supervisor=digest(out/"player.py"),v4Adapter=digest(adapter),
                starter=digest(out/"capture-baseline.py"),sources=pins["sources"],localQualification=digest(pilot/"result.json"))


def run(p, path):
    assert bank.state()==1 and tuple(p["arms"])==ARMS
    for name,h in (p["hashes"]|p["remoteHashes"]).items():
        assert digest(ROOT/name)==h,name
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    build = install(p,out)
    save(out/"build.json",build)
    resources = bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes = bank.shared.bounded.LANES = resources["lanes"]
    save(out/"allocation.json",resources)
    def check_lane(i):
        dest = out/"isolation"/str(i)
        dest.mkdir(parents=True)
        result = bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--lane",dest],dest/"worker",i,timeout=90)
        return result["returncode"]==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        passed = list(pool.map(check_lane,range(len(lanes))))
    save(out/"isolation"/"result.json",dict(passed=passed,cyclesPerLane=40))
    assert all(passed)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    original_actor = match_jobs.actor
    for color in COLORS:
        dest = out/"parity"/color
        dest.mkdir(parents=True)
        def parity_actor(plan,log,seed,brain,**kwargs):
            args = original_actor(plan,log,seed,brain,**kwargs)
            if brain==out/"brain":
                args[args.index(str(Path(match_jobs.player.__file__)))] = str(out/"player.py")
                args.insert(1,"FOGITOS_OPENING_CREDIT=off")
            return args
        with patch.object(match_jobs,"actor",parity_actor):
            save(dest/"result.json",match_jobs.probe(p,dest,dict(stage="parity",white=color=="white",seed=p["probeSeed"])))
    for stage in ("safety","match"):
        with patch.object(match_jobs,"__file__",__file__):
            rows = match_jobs.execute(p,path,stage,roster(p,stage),lanes)
        score = summarize(p,rows,stage)
        save(out/(stage+"-summary.json"),score)
        assert digest(out/"brain")==build["brain"] and digest(out/"player.py")==build["supervisor"]
        if not score["advance"] or stage=="match":
            save(out/"result.json",dict(stage=stage,status="complete",scores=score))
            break


if __name__=="__main__":
    path = Path(sys.argv[1]).resolve()
    plan = read(path)
    if len(sys.argv)==2:
        with bank.compute_slot("Play three opening budgets across three opponent styles"):
            run(plan,path)
    elif sys.argv[2]=="--lane":
        with patch.object(lane_test,"ObservedStops",patient.PatientStops):
            lane_test.lane_contract(Path(sys.argv[3]))
    else:
        play(plan,Path(sys.argv[2]))
