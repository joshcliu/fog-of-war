"""Play common-action expansion against submitted V6 on both sides of matched openings."""
from collections import Counter
import json
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import read, write_gz
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_common_action import build, contracts
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_paired_preference.playing_match import fixtures
from benchmarks.v6_phase_clock.matrix import interval


def receipts(path, moves, focal, enabled, failed):
    turns = [json.loads(line) for line in path.read_bytes().splitlines()] if path.exists() else []
    n = len(moves)
    assert n-1 <= len(turns) <= n + int(failed)
    assert [row["move"] for row in turns[:n]] == moves[:len(turns)]
    policies = [row for row in turns[:n] if "pmax" in row]
    for row in policies:
        if focal:
            assert row["commonAction"] is enabled
            assert 0 <= row["pairedBelowRoot"] <= row["pairedPublications"]
            assert 0 <= row["pairedValueChanges"] <= row["pairedPublications"]
            if not enabled:
                assert row["pairedPublications"] == 0
        else:
            assert "commonAction" not in row
    if path.exists():
        shared.compress(path)
    return dict(policies=len(policies), pairedTurns=sum(r.get("pairedPublications", 0)>0 for r in policies),
                published=sum(r.get("pairedPublications", 0) for r in policies),
                belowRoot=sum(r.get("pairedBelowRoot", 0) for r in policies),
                sources=dict(Counter(r["decisionSource"] for r in turns[:n])),
                iterations=sum(r["iterations"] for r in policies), missingFinal=max(0,n-len(turns)))


def play(plan, dest):
    spec = read(dest / "spec.json")
    clock = plan["safetyClock"] if spec["stage"] == "safety" else plan["clock"]
    commands = []
    sides = ("white", "black")
    for side in sides:
        focal = side == spec["color"]
        enabled = focal and spec["arm"] == "paired"
        argv = command(plan, spec["arm"] if focal else "reserve", spec[side+"Seed"], dest/(side+".jsonl"))
        commands.append(["env", f"FOW_COMMON_ACTION={int(enabled)}", *argv])
    shared.save(dest/"receipt.json", dict(commands=commands,clock=clock))
    events = []
    out = ROOT / plan["output"]
    names = [spec["arm"] if s == spec["color"] else "submitted-v6" for s in sides]
    with (patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),
          patch.object(turn_isolation,"GroupControl",isolation.PreserveStops)):
        actor = shared.limited_bot(shared.isolated_bot(referee.Bot,events),out/"slots",6,dest/"startup.jsonl")
        with patch.object(referee,"Bot",actor):
            game = referee.run_match(*commands,base=clock[0],increment=clock[1],match_id=spec["id"],
                                     white_name=names[0],black_name=names[1])
    write_gz(dest/"replay.json.gz",game)
    write_gz(dest/"isolation.json.gz",events)
    audit_replay(game,clock)
    seats = {}
    for i, side in enumerate(sides):
        focal = side == spec["color"]
        moves = [f["move"] for f in game["frames"][i+1::2]]
        seats[side] = receipts(dest/(side+".jsonl"),moves,focal,focal and spec["arm"]=="paired",game.get("failedSide")==side)
    points = {"1-0":float(spec["color"]=="white"),"0-1":float(spec["color"]=="black"),"1/2-1/2":.5}[game["result"]]
    shared.save(dest/"score.json",dict(**spec,ok=True,points=points,seats=seats,plies=len(game["frames"])-1,
                                      reason=game["reason"],failedSide=game.get("failedSide")))


def summarize(plan, stage, rows):
    roster = {s["id"]:s for s in fixtures(plan,stage)}
    assert len(rows) == len(roster) and {r["id"] for r in rows} == roster.keys()
    for r in rows:
        assert r["ok"] and all(r[k]==v for k,v in roster[r["id"]].items())
    panels, rates = {}, {}
    for arm in plan["arms"]:
        cell = [r for r in rows if r["arm"]==arm]
        rates[arm] = [sum(r["points"] for r in cell if r["seed"]==seed)/2 for seed in sorted({r["seed"] for r in cell})]
        panels[arm] = dict(games=len(cell),points=sum(r["points"] for r in cell),
                           wdl=[sum(r["points"]==v for r in cell) for v in (1,.5,0)],
                           whitePoints=sum(r["points"] for r in cell if r["color"]=="white"),
                           published=sum(r["seats"][r["color"]]["published"] for r in cell),
                           pairedTurns=sum(r["seats"][r["color"]]["pairedTurns"] for r in cell),
                           belowRoot=sum(r["seats"][r["color"]]["belowRoot"] for r in cell),
                           policies=sum(r["seats"][r["color"]]["policies"] for r in cell),
                           forfeits=sum(bool(r["failedSide"]) for r in cell),score=interval(rates[arm]))
    gain = interval([a-b for a,b in zip(rates["paired"],rates["control"],strict=True)])
    clean = not any(a["forfeits"] for a in panels.values())
    return dict(arms=panels,pairedGain=gain,targetMet=(stage=="match" and clean and panels["paired"]["points"]>=37.5
                and panels["paired"]["published"]>0 and gain["estimate"]>0))


def run(plan, path):
    assert state()==1
    for name, pin in (plan["hashes"] | plan["remoteHashes"]).items():
        if shared.sha(ROOT/name) != pin:
            raise ValueError("Changed input: "+name)
    out = ROOT / plan["output"]
    pilot = read(ROOT / plan["qualification"])
    assert pilot["qualifies"] and pilot["privateTurns"] == pilot["verifiedWitnesses"] == 144
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    binary = build.build(ROOT/plan["base"],out)
    engine, frozen = ROOT/plan["stockfish"], ROOT/plan["reserveBrain"]
    identities = {str(p.relative_to(ROOT)):shared.sha(p) for p in (binary,engine,frozen)}
    shared.save(out/"build.json",dict(binaries=identities,sources={p.name:shared.sha(p) for p in (out/"sources").iterdir() if p.is_file()}))
    shared.save(out/"qualification.json",contracts.check(binary,frozen,engine))
    allocation = shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes = shared.bounded.LANES = allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()

    def worker(spec,lane):
        dest = out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        status = shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest], dest/"worker",lane,timeout=3600)
        if status["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1200:])
        return read(dest/"score.json")

    def publish(row):
        with (out/"closed.jsonl").open("a") as stream:
            print(json.dumps(row),file=stream)

    for stage in ("safety","match"):
        jobs = fixtures(plan,stage)
        shared.save(out/(stage+"-fixtures.json"),jobs)
        rows = shared.schedule(jobs,lanes,worker,publish)
        report = summarize(plan,stage,rows)
        shared.save(out/(stage+"-summary.json"),report)
        if any(shared.sha(ROOT/k)!=v for k,v in identities.items()) or any("startup" in r["reason"].lower() for r in rows):
            raise RuntimeError("Provenance or startup failure")
        if stage=="safety" and (any(r["failedSide"] for r in rows) or not report["arms"]["paired"]["published"]):
            raise RuntimeError("Safety or activation gate failed")


if __name__ == "__main__":
    protocol = Path(sys.argv[1]).resolve()
    plan = read(protocol)
    if len(sys.argv)==3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            run(plan,protocol)
