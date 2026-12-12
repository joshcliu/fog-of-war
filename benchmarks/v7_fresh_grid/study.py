"""Matched fresh-board screens on the archived fast v7 updater."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "benchmarks/v7_belief_tail"))
from rematch import audit_starts, engine, field, ready
from head_to_head import original_command


def build(plan, out):
    parent = ROOT / plan["previousStudy"]
    receipt = field.read(parent / "build.json")
    src = out / "sources"
    shutil.copytree(parent / "sources", src)
    assert {p.name: engine.digest(p) for p in src.iterdir() if p.is_file()} == receipt["sources"]
    search = src / "search.hpp"
    body = search.read_text()
    # Read the arm once per search object. Each actor is its own process.
    body = engine.replace_once(body, "size_t carried=0,", """
    const size_t fresh_floor = std::getenv("FOGITOS_FRESH_FLOOR")
        ? std::stoul(std::getenv("FOGITOS_FRESH_FLOOR")) : 0;
    size_t ordinary_refill=0, requested_refill=0;
    size_t carried=0,""")
    anchor = "size_t wanted=goal>in_actual?goal-in_actual:0;"
    body = engine.replace_once(body, anchor, anchor + '\n        ordinary_refill=wanted;\n'
                               + (HERE / "refill.inc").read_text() + '        requested_refill=wanted;')
    anchor = 'm.set("freshWorlds",fresh_roots);'
    search.write_text(engine.replace_once(body, anchor, anchor + """
        m.set("freshFloor",fresh_floor);m.set("ordinaryRefill",ordinary_refill);
        m.set("requestedRefill",requested_refill);"""))
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src/"brain.cpp", "-o", out/"brain"], check=True)
    return dict(brain=engine.digest(out/"brain"), control=receipt["brain"], search=engine.digest(search),
                parent=plan["previousStudy"])


def roster(plan):
    specs = []
    for row in field.fixture(plan, "match"):
        if row["arm"] == "challenger":
            for k in plan["floors"]:
                specs.append(dict(row, freshFloor=k, id=row["id"].replace("challenger", f"fresh{k}")))
    return specs


def command(plan, spec, side, out, dest):
    if side != spec["color"]:
        return original_command(plan, spec, side, out, dest)
    k = spec["freshFloor"]
    brain = (out if k else ROOT / plan["previousStudy"]) / "brain"
    args = field.jobs.actor(plan, dest / (side + ".jsonl"), spec[side+"Seed"], brain)
    args[1:1] = ["FOGITOS_EXACT_BELIEF=1", f"FOGITOS_FRESH_FLOOR={k}"]
    return [*args, "--laboratory"]


def game(plan, dest):
    ready(plan, dest)
    with patch.object(field, "command", command):
        field.play(plan, dest)
    row = field.read(dest / "audited.json")
    k = row["freshFloor"]
    log = dest / (row["color"] + ".jsonl.gz")
    metrics = Counter()
    if log.exists():
        with gzip.open(log, "rt") as stream:
            for t in map(json.loads, stream):
                if "beliefSeconds" in t:
                    assert t["combinedBelief"]
                if t["decisionSource"] != "search":
                    continue
                assert t["tacticalEnabled"]
                carried = t["carriedWorlds"] - t["offPathWorlds"]
                ordinary = max(0, min(32, t["positions"]) - carried)
                fresh = t["freshWorlds"]
                if k:
                    assert t["freshFloor"] == k and t["ordinaryRefill"] == ordinary
                    assert fresh <= t["requestedRefill"] <= max(ordinary, k)
                    assert carried or t["requestedRefill"] == ordinary
                else:
                    assert "freshFloor" not in t and fresh <= ordinary
                metrics.update(searches=1, carriedSearches=int(carried>0), addedTurns=int(fresh>ordinary),
                               extraBoards=max(0, fresh-ordinary), freshBoards=fresh,
                               samplerTimeouts=int(t["samplerExpired"]), constructionSeconds=t["constructionSeconds"],
                               iterations=t["iterations"], searchSeconds=t["searchSeconds"])
    else:
        assert row["forfeit"]
    row["usage"] = dict(metrics)
    field.save(dest/"audited.json", row)
    if row["forfeit"] and (row["plies"] == 0 or "startup" in row["reason"].lower()):
        field.save(ROOT/plan["output"]/"startup-failures"/(row["id"]+".json"), row)


def summarize(plan, specs, rows):
    expected = {s["id"]: s for s in specs}
    assert len(rows) == len(expected) == len({r["id"] for r in rows}) == len(plan["floors"])*24
    assert all(all(r[key] == val for key, val in expected[r["id"]].items()) for r in rows)
    cells = {(r["freshFloor"],r["seed"],r["color"]):r["points"] for r in rows}
    seeds = sorted({r["seed"] for r in rows})
    assert len(seeds) == 12 and len(cells) == len(rows)
    def shares(k):
        return [sum(cells[k,s,color] for color in field.SIDES)/2 for s in seeds]
    def interval(values):
        rng = random.Random(plan["bootstrapSeed"])
        samples = sorted(sum(rng.choices(values,k=12))/12 for _ in range(20000))
        return [samples[499], samples[19499]]
    baseline = shares(0)
    arms = {}
    for k in plan["floors"]:
        arm = [r for r in rows if r["freshFloor"] == k]
        delta = [a-b for a,b in zip(shares(k),baseline)]
        usage = Counter()
        for r in arm:
            usage.update(r["usage"])
            side=r["seats"].get(r["color"],{})
            usage["fallbackTurns"]+=side.get("fallbackTurns",0)
        arms[k] = dict(points=sum(r["points"] for r in arm), games=len(arm),
                       wdl={n:sum(r["points"]==p for r in arm) for n,p in (("W",1),("D",.5),("L",0))},
                       byColor={s:sum(r["points"] for r in arm if r["color"]==s) for s in field.SIDES},
                       score95=interval(shares(k)), deltaVsZero=statistics.mean(delta), delta95=interval(delta),
                       forfeits=[dict(game=r["id"],side=r["forfeit"],reason=r["reason"]) for r in arm if r["forfeit"]],
                       usage=dict(usage))
    eligible = [k for k in plan["floors"] if k and arms[k]["points"]>=15 and arms[k]["deltaVsZero"]>0
                and not arms[k]["forfeits"] and not arms[0]["forfeits"] and arms[k]["usage"].get("addedTurns",0)>0]
    return dict(arms=arms, nominate=min(eligible,key=lambda k:(-arms[k]["points"],k)) if eligible else None)


def run(plan, path):
    for name,digest in (plan["hashes"] | plan["remoteHashes"]).items():
        assert engine.digest(ROOT/name)==digest, name
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    field.save(out/"protocol.json",plan)
    receipt=build(plan,out)
    field.save(out/"build.json",receipt)
    alloc=field.bank.shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes=field.bank.shared.bounded.LANES=alloc["lanes"]
    field.save(out/"allocation.json",alloc)

    def check_lane(i):
        dest=out/"isolation"/str(i)
        dest.mkdir(parents=True)
        check=field.bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--lane",dest],
                                                   dest/"worker",i,timeout=120)
        assert check["returncode"]==0, i
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        list(pool.map(check_lane,range(len(lanes))))
    (out/"slots").mkdir()
    (out/"slots"/"0").touch()
    (out/"startup-failures").mkdir()
    for side in field.SIDES:
        dest=out/"parity"/side
        dest.mkdir(parents=True)
        field.save(dest/"result.json",field.jobs.probe(plan,dest,dict(stage="parity",white=side=="white",seed=plan["probeSeed"])))
    specs=roster(plan)
    with patch.object(field.jobs,"__file__",__file__):
        rows=field.jobs.execute(plan,path,"match",specs,lanes)
    result=summarize(plan,specs,rows)
    field.save(out/"startup-audit.json",audit_starts(sorted((out/"match").glob("*/startup.jsonl")),1))
    assert engine.digest(out/"brain")==receipt["brain"]
    field.save(out/"result.json",result)
    print(json.dumps(result),flush=True)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limit=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limit(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan["id"]):
                run(plan,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            failures=ROOT/plan["output"]/"startup-failures"
            if len(list(failures.iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup forfeits; hold further games for review")
            game(plan,Path(sys.argv[2]))
