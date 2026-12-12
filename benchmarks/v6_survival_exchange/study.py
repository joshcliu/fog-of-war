"""Four frozen leaf evaluations under identical clocks and game seeds."""
from collections import Counter
import json
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import read, write_gz
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_paired_preference.playing_match import fixtures
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_survival_exchange import build

SIDES = ("white", "black")


def play(plan, dest):
    spec = read(dest/"spec.json")
    clock = plan["safetyClock" if spec["stage"] == "safety" else "clock"]
    commands, names = [], []
    for side in SIDES:
        focal = side == spec["color"]
        role = spec["arm"] if focal else "reserve"
        settings = build.flags(role if focal else "control")
        cmd = command(plan, role, spec[side+"Seed"], dest/(side+".jsonl"))
        commands.append(["env", *[f"{key}={value}" for key,value in settings.items()], *cmd])
        names.append(role if focal else "submitted-v6")
    shared.save(dest/"receipt.json", dict(commands=commands, clock=clock))
    events = []
    with (patch.object(turn_isolation, "owned_snapshot", isolation.snapshot),
          patch.object(turn_isolation, "GroupControl", isolation.PreserveStops)):
        bot = shared.limited_bot(shared.isolated_bot(referee.Bot, events), ROOT/plan["output"]/"slots",
                                 6, dest/"startup.jsonl")
        with patch.object(referee, "Bot", bot):
            game = referee.run_match(*commands, base=clock[0], increment=clock[1], match_id=spec["id"],
                                     white_name=names[0], black_name=names[1])
    write_gz(dest/"replay.json.gz", game)
    write_gz(dest/"isolation.json.gz", events)
    audit_replay(game, clock)
    seats = {}
    for index,side in enumerate(SIDES):
        path = dest/(side+".jsonl")
        rows = list(map(json.loads,path.read_bytes().splitlines())) if path.exists() else []
        moves = [f["move"] for f in game["frames"][index+1::2]]
        assert len(moves)-1 <= len(rows) <= len(moves) + int(game.get("failedSide")==side)
        assert [r["move"] for r in rows[:len(moves)]] == moves[:len(rows)]
        policies = [r for r in rows[:len(moves)] if "pmax" in r]
        for row in policies:
            build.verify(row, side==spec["color"], spec["arm"])
        seats[side] = dict(sources=dict(Counter(r["decisionSource"] for r in rows[:len(moves)])),
                           policies=len(policies), iterations=sum(r["iterations"] for r in policies),
                           horizon=sum(r.get("horizonLeaves",0) for r in policies),
                           exchange=sum(r.get("exchangeChanges",0) for r in policies),
                           missingFinal=max(0,len(moves)-len(rows)))
        if path.exists():
            shared.compress(path)
    pts = {"1-0":float(spec["color"]=="white"), "0-1":float(spec["color"]=="black"), "1/2-1/2":.5}
    shared.save(dest/"score.json", dict(**spec, ok=True, points=pts[game["result"]], seats=seats,
                                        reason=game["reason"], failedSide=game.get("failedSide"), plies=len(game["frames"])-1))


def summary(plan, stage, rows):
    roster = {s["id"]:s for s in fixtures(plan,stage)}
    assert {r["id"] for r in rows} == roster.keys() and len(rows)==len(roster)
    assert all(r["ok"] and all(r[k]==v for k,v in roster[r["id"]].items()) for r in rows)
    rates, panels = {}, {}
    for arm in plan["arms"]:
        games = [r for r in rows if r["arm"]==arm]
        seeds = sorted({r["seed"] for r in games})
        rates[arm] = [sum(r["points"] for r in games if r["seed"]==s)/2 for s in seeds]
        data = [r["seats"][r["color"]] for r in games]
        panels[arm] = dict(games=len(games), points=sum(r["points"] for r in games),
                           wdl=[sum(r["points"]==p for r in games) for p in (1,.5,0)],
                           white=sum(r["points"] for r in games if r["color"]=="white"),
                           forfeits=sum(bool(r["failedSide"]) for r in games), score=interval(rates[arm]),
                           work={k:sum(d[k] for d in data) for k in ("policies","horizon","exchange","iterations")})
    gains = {a:interval([x-y for x,y in zip(rates["combined"],rates[a],strict=True)])
             for a in rates if a!="combined"}
    interaction = interval([b-h-e+c for b,h,e,c in zip(
        *(rates[a] for a in ("combined","horizon","exchange","control")),strict=True)])
    return dict(arms=panels, combinedMinus=gains, interaction=interaction,
                targetMet=stage=="match" and panels["combined"]["points"]>=37.5
                          and gains["control"]["estimate"]>0 and not any(p["forfeits"] for p in panels.values()))


def run(plan, protocol):
    assert state()==1
    for name, digest in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=digest:
            raise ValueError("Changed input "+name)
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol,out/"protocol.json")
    binary = build.build(plan,out)
    identities = {str(p.relative_to(ROOT)):shared.sha(p) for p in (binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"])}
    shared.save(out/"build.json",dict(binaries=identities, sources={p.name:shared.sha(p) for p in (out/"sources").iterdir() if p.is_file()}))
    shared.save(out/"qualification.json",build.qualify(plan,out,binary))
    allocation = shared.hardware(plan["resources"], plan["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",allocation)
    lanes = shared.bounded.LANES = allocation["lanes"]
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()

    def worker(spec,lane):
        dest = out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        receipt = shared.bounded.run_logged([sys.executable,"-Bu",__file__,protocol,dest],dest/"worker",lane,timeout=3600)
        if receipt["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1500:])
        return read(dest/"score.json")

    def publish(row):
        with (out/"closed.jsonl").open("a") as log:
            print(json.dumps(row), file=log)

    for stage in ("safety", "match"):
        jobs = fixtures(plan,stage)
        shared.save(out/(stage+"-fixtures.json"),jobs)
        rows = shared.schedule(jobs,lanes,worker,publish)
        report = summary(plan,stage,rows)
        shared.save(out/(stage+"-summary.json"),report)
        if any(shared.sha(ROOT/n)!=v for n,v in identities.items()) or any("startup" in r["reason"].lower() for r in rows):
            raise ValueError("Provenance or startup failure")
        if stage=="safety":
            for arm,(h,e) in build.ARMS.items():
                panel = report["arms"][arm]
                assert not panel["forfeits"] and (panel["work"]["horizon"]>0)==h and (panel["work"]["exchange"]>0)==e


if __name__=="__main__":
    protocol = Path(sys.argv[1]).resolve()
    plan = read(protocol)
    if len(sys.argv)==3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            run(plan,protocol)
