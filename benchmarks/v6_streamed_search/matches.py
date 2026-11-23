"""Conditional equal-clock match against the submitted v6 worker."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import read,write_gz
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_phase_clock.matrix import interval


def play(plan,dest):
    spec=read(dest/"spec.json")
    clock=plan["clock"] if spec["stage"]=="match" else plan["safetyClock"]
    sides=("white","black")
    argv=[]
    for s in sides:
        focal=s==spec["color"]
        n=spec["workers"] if focal else 0
        args=command(plan,"candidate" if focal else "reserve",spec[s+"Seed"],dest/(s+".jsonl"))
        argv.append(["env",f"FOW_STREAMED_SEARCH={n}",*args])
    events=[]
    shared.save(dest/"receipt.json",dict(commands=argv,clock=clock))
    with (patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),
          patch.object(turn_isolation,"GroupControl",isolation.PreserveStops)):
        bot=shared.limited_bot(shared.isolated_bot(referee.Bot,events),ROOT/plan["output"]/"slots",6,dest/"startup.jsonl")
        with patch.object(referee,"Bot",bot):
            names=[spec["arm"] if s==spec["color"] else "submitted-v6" for s in sides]
            game=referee.run_match(*argv,base=clock[0],increment=clock[1],match_id=spec["id"],white_name=names[0],black_name=names[1])
    write_gz(dest/"replay.json.gz",game)
    write_gz(dest/"isolation.json.gz",events)
    audit_replay(game,clock)
    stats={}
    for i,s in enumerate(sides):
        path=dest/(s+".jsonl")
        rows=[json.loads(line) for line in path.read_bytes().splitlines()] if path.exists() else []
        moves=[f["move"] for f in game["frames"][i+1::2]]
        assert len(moves)-1<=len(rows)<=len(moves)+int(game.get("failedSide")==s)
        rows=rows[:len(moves)]
        assert [r["move"] for r in rows]==moves[:len(rows)]
        hits=sum(r.get("rootHits",0) for r in rows)
        if s!=spec["color"] or not spec["workers"]: assert not hits
        stats[s]=dict(reused=hits,sources=dict(Counter(r["decisionSource"] for r in rows)),missingFinal=len(moves)-len(rows))
        if path.exists(): shared.compress(path)
    points={"1-0":float(spec["color"]=="white"),"0-1":float(spec["color"]=="black"),"1/2-1/2":0.5}
    shared.save(dest/"score.json",dict(**spec,points=points[game["result"]],reason=game["reason"],
                                     forfeit=game.get("failedSide"),seats=stats))


def run_matches(plan,protocol,mode):
    out=ROOT/plan["output"]
    alloc=shared.hardware(plan["resources"],50)
    shared.save(out/"playing-allocation.json",alloc)
    lanes=shared.bounded.LANES=alloc["lanes"]
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()
    def worker(spec,lane):
        dest=out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True)
        shared.save(dest/"spec.json",spec)
        report=shared.bounded.run_logged([sys.executable,"-Bu",__file__,protocol,dest],dest/"worker",lane)
        if report["returncode"]: raise RuntimeError(f"{spec['id']} failed")
        return dict(ok=True,row=read(dest/"score.json"))
    for stage in ("safety","match"):
        count=4 if stage=="safety" else 25
        first=plan["safetySeed"] if stage=="safety" else plan["firstSeed"]
        roster=fixtures(dict(plan,pairs=count,firstSeed=first,arms=["stream","control"]))
        for s in roster: s.update(stage=stage,workers=mode if s["arm"]=="stream" else 0)
        random.Random(first).shuffle(roster)
        shared.save(out/(stage+"-fixtures.json"),roster)
        def publish(row):
            with (out/(stage+"-closed.jsonl")).open("a") as file: print(json.dumps(row),file=file)
        envelopes=shared.schedule(roster,lanes,worker,publish)
        if len(envelopes)!=len(roster) or any(not e["ok"] for e in envelopes): raise RuntimeError("incomplete games; see receipts")
        rows=[r["row"] for r in envelopes]
        scores={}; rates={}
        for arm in ["control","stream"]:
            panel=[r for r in rows if r["arm"]==arm]
            rates[arm]=[sum(r["points"] for r in panel if r["seed"]==seed)/2 for seed in range(first,first+count)]
            scores[arm]=dict(points=sum(r["points"] for r in panel),games=len(panel),forfeits=sum(bool(r["forfeit"]) for r in panel),
                             reused=sum(r["seats"][r["color"]]["reused"] for r in panel),score=interval(rates[arm]))
        delta=interval([a-b for a,b in zip(rates["stream"],rates["control"],strict=True)])
        shared.save(out/(stage+"-summary.json"),dict(scores=scores,pairedDifference=delta))
        if any(r["forfeit"] for r in rows) and stage=="safety": raise RuntimeError("safety forfeit")
        if stage=="safety" and not scores["stream"]["reused"]: raise RuntimeError("safety arm did not use preparation")
        assert shared.sha(out/"brain")==read(out/"build.json")["sha256"]
        assert all(shared.sha(ROOT/path)==pin for path,pin in plan["remoteHashes"].items())


if __name__=="__main__": play(read(Path(sys.argv[1])),Path(sys.argv[2]))
