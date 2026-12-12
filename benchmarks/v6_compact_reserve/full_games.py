"""Prospective full games with the exact Linux packed-reserve binary that qualified."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve.ablation import command as native_command
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.v6_misty_transfers import isolation

population_command = population.command
ARMS = ("packed", "flat")
OPPONENTS = ("reserve", "frozen", "adaptive")


def command(plan, role, seed, log):
    if role in ARMS:
        # Use the same frozen binary for the two representations, including standby.
        own_plan = dict(plan, reserveBrain=plan["candidateBrain"])
        cmd = native_command(own_plan, "reserve", seed, log)
        return ["env", f"FOGITOS_PACKED_RESERVE={int(role == 'packed')}", *cmd]
    if role in ("reserve", "frozen"):
        return native_command(plan, role, seed, log)
    if role == "adaptive":
        return population_command(plan, role, seed, log)
    raise ValueError(role)


def play(plan, directory):
    s = json.loads((directory/"spec.json").read_text())
    with patch.object(turn_isolation, "owned_snapshot", isolation.snapshot), \
         patch.object(turn_isolation, "GroupControl", isolation.PreserveStops), \
         patch.object(population, "command", command):
        population.play(plan, directory)
    score = json.loads((directory/"score.json").read_text())
    receipt = json.loads((directory/"receipt.json").read_text())
    seat = population.SIDES.index(s["color"])
    cmd = receipt["commands"][seat]
    assert cmd[1] == f"FOGITOS_PACKED_RESERVE={int(s['arm']=='packed')}"
    assert cmd[cmd.index("--brain")+1] == str(ROOT/plan["candidateBrain"])
    log = directory/(s["color"]+".jsonl.gz")
    turns=[]
    if log.exists():
        with gzip.open(log,"rt") as stream:
            turns = [json.loads(line) for line in stream]
    elif not score["failedSide"]:
        raise ValueError("Missing trace for completed game")
    def maximum(key):
        return max((int(t.get(key,0)) for t in turns), default=0)
    width = maximum("reserveBoards")
    assert width <= (491520 if s["arm"]=="packed" else 262144)
    score.update(peakReserve=width, attempts=maximum("reserveAttempts"), recoveries=maximum("reserveSuccesses"),
                 decisions=dict(Counter(t["decisionSource"] for t in turns)),
                 minimumBank=min((t["bank"] for t in turns),default=None))
    shared.save(directory/"score.json",score)


def fixtures(plan,stage):
    start = plan["safetySeed"] if stage=="safety" else plan["firstSeed"]
    pairs = 1 if stage=="safety" else 12
    return [dict(id=f"{arm}-{op}-{seed}-{color}",arm=arm,opponent=op,seed=seed,color=color,stage=stage)
            for arm in ARMS for op in OPPONENTS for seed in range(start,start+pairs) for color in population.SIDES]


def summarize(plan,rows):
    lookup={(r["arm"],r["opponent"],r["seed"],r["color"]):r for r in rows}
    assert len(lookup)==len(rows)==144
    cells={}
    differences={}
    for op in OPPONENTS:
        for arm in ARMS:
            panel=[lookup[arm,op,seed,color] for seed in range(plan["firstSeed"],plan["firstSeed"]+12)
                   for color in population.SIDES]
            cells[arm+"/"+op]=dict(**shared.stats(panel),ownForfeits=sum(r["failedSide"]==r["color"] for r in panel),
                   extraReserveGames=sum(r["peakReserve"]>262144 for r in panel),
                   recoveryGames=sum(r["recoveries"]>0 for r in panel),attemptGames=sum(r["attempts"]>0 for r in panel))
        differences[op]=cells["packed/"+op]["points"]-cells["flat/"+op]["points"]
    direct=cells["packed/reserve"]
    pass_screen=(direct["points"] >= 15 and differences["reserve"]>0 and
             min(differences["frozen"],differences["adaptive"])>=-2 and differences["frozen"]+differences["adaptive"]>0
             and sum(cells["packed/"+op]["extraReserveGames"] for op in OPPONENTS)>0
             and not any(c["forfeits"] for c in cells.values()))
    return dict(panels=cells,matchedPointDifferences=differences,eligibleForFreshConfirmation=pass_screen)


def run(path,plan):
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=pin:
            raise ValueError("Changed input "+name)
    historic=json.loads((ROOT/plan["diagnostic"]/"summary.json").read_text())
    assert historic["gate"] and not historic["lost"] and len(historic["gained"])>=2
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot):
        shared.save(out/"isolation-contract.json",isolation.contract())
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    alloc=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.bounded.LANES=alloc["lanes"]
    shared.save(out/"allocation.json",alloc)
    def worker(s,lane):
        dest=out/s["stage"]/s["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",s)
        receipt=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=3600)
        if receipt["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1000:])
        return json.loads((dest/"score.json").read_text())
    def publish(r):
        with (out/"closed.jsonl").open("a") as stream:
            print(json.dumps(r),file=stream)
    for stage in ("safety","match"):
        specs=fixtures(plan,stage)
        random.Random(plan["firstSeed"] + int(stage=="match")).shuffle(specs)
        rows=shared.schedule(specs,alloc["lanes"],worker,publish)
        assert len(rows)==len(specs) and all(r["ok"] for r in rows)
        if stage=="safety":
            passed=all(not r["failedSide"] for r in rows)
            shared.save(out/"safety.json",dict(passed=passed,games=len(rows)))
            if not passed:
                raise RuntimeError("Short-game safety failure")
        else:
            shared.save(out/"summary.json",summarize(plan,rows))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_text())
    if len(sys.argv)==3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            run(path,plan)
