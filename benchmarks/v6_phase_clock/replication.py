"""Repeat the v6 timing matrix with archived binaries and crossed RNG streams."""
from collections import Counter
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_phase_clock import matrix
from benchmarks.v6_misty_transfers import isolation
from benchmarks.misty_rules_baselines import turn_isolation

shared = matrix.shared
SIDES = matrix.population.SIDES


def fixtures(plan):
    games = matrix.schedule(plan)
    for game in games:
        low = game["seed"]
        high = low + plan["seedOffset"]
        white_low = (low-plan["firstSeed"]) % 2 == 0
        game["whiteSeed"], game["blackSeed"] = (low, high) if white_low else (high, low)
    return games


def play(plan, dest):
    spec = json.loads((dest/"spec.json").read_bytes())
    candidate_plan = dict(plan, output=plan["candidateDirectory"])
    original = matrix.command

    def seated_command(_, arm, seed, logfile, rounds=0):
        # The parent runner names the telemetry file after the actual seat.
        side = logfile.stem
        expected_arm = spec["arm"] if side == spec["color"] else spec["opponent"]
        assert side in SIDES and arm == expected_arm
        return original(candidate_plan, arm, spec[side+"Seed"], logfile, rounds)

    with patch.object(matrix, "command", seated_command):
        matrix.linux_game(plan, dest)
    receipt = json.loads((dest/"receipt.json").read_bytes())
    assert receipt["clock"] == plan["clock"]
    for side, argv in zip(SIDES, receipt["commands"], strict=True):
        assert int(argv[argv.index("--seed")+1]) == spec[side+"Seed"]
        path = plan["candidateDirectory"]+"/brain" if side == spec["color"] else plan["reserveBrain"]
        assert Path(argv[argv.index("--brain")+1]) == ROOT/path
        assert argv[argv.index("--rounds")+1] == "0"


def summarize(plan, rows):
    expected = {g["id"]:g for g in fixtures(plan)}
    assert len(rows) == len({r["id"] for r in rows}) == len(expected)
    for row in rows:
        assert row["ok"] and all(row[k] == v for k,v in expected[row["id"]].items())
    pairs, panels = {}, {}
    for arm in plan["arms"]:
        cell = [r for r in rows if r["arm"] == arm]
        pairs[arm] = [sum(r["points"] for r in cell if r["seed"] == seed)/2
                      for seed in range(plan["firstSeed"],plan["firstSeed"]+plan["pairs"])]
        sources = Counter()
        for r in cell:
            sources.update(r["candidateSources"])
        panels[arm] = dict(games=len(cell),points=sum(r["points"] for r in cell),
            wdl=[sum(r["points"] == v for r in cell) for v in (1,.5,0)],
            ownForfeits=sum(r["failedSide"] == r["color"] for r in cell),
            forfeits=sum(bool(r["failedSide"]) for r in cell),sources=dict(sources),
            whitePoints=sum(r["points"] for r in cell if r["color"]=="white"),
            below20=sum(r["timing"]["minBank"] is not None and r["timing"]["minBank"] < 20 for r in cell),
            score=matrix.interval(pairs[arm]))
    effects = {k:[] for k in ("belief","opening","interaction")}
    for c,b,o,x in zip(*(pairs[a] for a in ("control","belief","opening","both")), strict=True):
        effects["belief"].append(((b-c)+(x-o))/2)
        effects["opening"].append(((o-c)+(x-b))/2)
        effects["interaction"].append(x-o-b+c)
    for arm in plan["arms"]:
        panels[arm]["gainOverControl"] = matrix.interval([a-c for a,c in zip(pairs[arm],pairs["control"],strict=True)])
    return dict(games=len(rows),panels=panels,effects={k:matrix.interval(v) for k,v in effects.items()})


def run(path, plan):
    for name, digest in (plan["remoteHashes"] | plan["hashes"]).items():
        if shared.sha(ROOT/name) != digest:
            raise ValueError("Input mismatch: "+name)
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out/"protocol.json")
    tasks = fixtures(plan)
    assert len(tasks) == len({g["id"] for g in tasks}) == 200
    for arm in plan["arms"]:
        cell = [g for g in tasks if g["arm"] == arm]
        assert len(cell) == 50 and len({(g["seed"],g["color"]) for g in cell}) == 50
        assert sum(g[g["color"]+"Seed"] == g["seed"] for g in cell) == 25
    shared.save(out/"fixtures.json", tasks)
    candidate = ROOT/plan["candidateDirectory"]/"brain"
    qualification = matrix.contracts.run(candidate,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"])
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot):
        qualification["isolation"] = isolation.contract()
    shared.save(out/"qualification.json",qualification)
    allocation = shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.bounded.LANES = allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()

    def worker(spec,lane):
        dest = out/"match"/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rec = shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),str(dest)],dest/"worker",lane,timeout=3600)
        if rec["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
        return json.loads((dest/"score.json").read_bytes())

    def publish(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)

    random.Random(plan["firstSeed"]).shuffle(tasks)
    rows = shared.schedule(tasks,allocation["lanes"],worker,publish)
    if len(rows) != len(tasks) or any(not r["ok"] for r in rows):
        raise RuntimeError("Infrastructure failure, inspect closed.jsonl")
    shared.save(out/"summary.json",summarize(plan,rows))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    protocol = json.loads(path.read_bytes())
    if len(sys.argv)==3:
        play(protocol,Path(sys.argv[2]))
    else:
        with compute_slot(protocol["id"]):
            run(path,protocol)
