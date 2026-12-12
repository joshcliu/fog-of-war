"""Fresh opening blocks for the exact updater using the existing v7 field referee."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import random
from collections import Counter
from statistics import mean
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_belief_tail import engine_study as engine
from benchmarks.v7_hidden_mobility import field

original_command = field.command


def build(source, out):
    src = out / "sources"
    shutil.copytree(source, src)
    p = field.read(engine.PLAN)
    path = src / "belief.cpp"
    assert engine.digest(path) == p["frozenSha"]
    body = engine.make_source(p)
    signature = "int fb_observe(void* p,const char* view,double seconds) {"
    body = engine.replace_once(body, signature, signature + """
    if(exactEngineEnabled) return engineObserve<true,true>(p,view,seconds);""")
    path.write_text('#include <cstdlib>\n#include <string>\nstatic const bool exactEngineEnabled = '
                    'std::getenv("FOGITOS_EXACT_BELIEF") && std::string(std::getenv("FOGITOS_EXACT_BELIEF"))=="1";\n' + body)
    brain = src / "brain.cpp"
    brain.write_text(engine.replace_once(brain.read_text(), 'm.set("beliefSeconds",elapsed);',
                    'm.flag("combinedBelief",exactEngineEnabled);m.set("beliefSeconds",elapsed);'))
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src / "brain.cpp", "-o", out / "brain"], check=True)


def command(p, spec, side, out, dest):
    if side == spec["color"] and spec["arm"] == "challenger":
        args = field.jobs.actor(p, dest / (side + ".jsonl"), spec[side+"Seed"], out / "brain", tactical=True)
        return [args[0], "FOGITOS_EXACT_BELIEF=1", *args[1:], "--laboratory"]
    return original_command(p, spec, side, out, dest)


def play(p, dest):
    with patch.object(field, "command", command):
        field.play(p, dest)
    row = field.read(dest / "audited.json")
    side = row["color"]
    log = dest / (side + ".jsonl.gz")
    if log.exists():
        with gzip.open(log, "rt") as f:
            telemetry = [json.loads(line) for line in f]
        applied = [t.get("combinedBelief", False) for t in telemetry if "beliefSeconds" in t]
        assert all(flag == (row["arm"] == "challenger") for flag in applied)
        row["enabledUpdates"] = sum(applied)
    else:
        assert row["forfeit"]
        row["enabledUpdates"] = 0
    field.save(dest / "audited.json", row)


def run(p, path):
    parent = field.read(ROOT / p["qualification"])
    assert parent["pairs"] == 8 and parent["forfeits"] == {"ordinary": 0, "combined": 0}
    for n, h in (p["hashes"] | p["remoteHashes"]).items():
        assert engine.digest(ROOT / n) == h, n
    out = ROOT / p["output"]
    out.mkdir(exist_ok=False)
    field.save(out / "protocol.json", p)
    build(ROOT / p["frozenExperiment"] / "sources", out)
    receipt = dict(brain=engine.digest(out / "brain"), sources={x.name:engine.digest(x) for x in (out/"sources").iterdir() if x.is_file()})
    field.save(out / "build.json", receipt)
    allocation = field.bank.shared.hardware(p["resources"], p["resources"]["maximumWorkers"])
    lanes = field.bank.shared.bounded.LANES = allocation["lanes"]
    field.save(out / "allocation.json", allocation)
    def check(i):
        dest = out / "isolation" / str(i)
        dest.mkdir(parents=True)
        proc = field.bank.shared.bounded.run_logged([sys.executable, "-Bu", __file__, path, "--lane", dest], dest/"worker", i, timeout=120)
        return proc["returncode"] == 0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        assert all(list(pool.map(check, range(len(lanes)))))
    (out / "slots").mkdir()
    for i in range(6):
        (out / "slots" / str(i)).touch()
    for side in field.SIDES:
        dest = out / "parity" / side
        dest.mkdir(parents=True)
        field.save(dest/"result.json", field.jobs.probe(p, dest, dict(stage="parity", white=side=="white", seed=p["probeSeed"])))
    roster = [r for r in field.fixture(p, "match") if r["arm"] == "challenger"]
    assert len(roster) == 200 and len(set(tuple(r["opening"]) for r in roster)) == 100
    with patch.object(field.jobs, "__file__", __file__):
        rows = field.jobs.execute(p, path, "match", roster, lanes)
    expected = {r["id"]:r for r in roster}
    assert len(rows) == len({r["id"] for r in rows}) == 200
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    blocks = {}
    for r in rows:
        blocks.setdefault(r["seed"], {})[r["color"]] = r["points"]
    assert len(blocks)==100 and all(set(x)=={"white","black"} for x in blocks.values())
    values = [mean(block.values()) for _,block in sorted(blocks.items())]
    rng = random.Random(p["bootstrapSeed"])
    ci = sorted(mean(rng.choices(values,k=len(values))) for _ in range(20000))
    score = sum(r["points"] for r in rows)
    result = dict(games=200, points=score, opponentPoints=200-score,
                  wdl=dict(Counter({t:sum(r["points"]==n for r in rows) for t,n in (("W",1),("D",.5),("L",0))})),
                  pairedScore95=[ci[499],ci[19499]], byColor={s:sum(r["points"] for r in rows if r["color"]==s) for s in field.SIDES},
                  forfeits=[{"game":r["id"],"side":r["forfeit"],"reason":r["reason"]} for r in rows if r["forfeit"]],
                  activeGames=sum(r["enabledUpdates"]>0 for r in rows))
    assert engine.digest(out/"brain")==receipt["brain"]
    field.save(out/"result.json",result)
    print(json.dumps(result),flush=True)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(plan["id"]):
            run(plan, path)
    elif sys.argv[2]=="--lane":
        with patch.object(field.prior.isolated_bank_study, "ObservedStops", field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        play(plan, Path(sys.argv[2]))
