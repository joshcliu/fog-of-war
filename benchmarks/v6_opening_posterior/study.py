"""Play an opponent-conditioned opening posterior against the unchanged submitted v6."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.misty_thp.launch import state
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import write_gz
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_opening_posterior.build import build
from benchmarks.v6_phase_clock import contracts, matrix, replication

shared = matrix.shared
SIDES = ("white","black")


def read(path):
    return json.loads(path.read_bytes())


def play(plan,dest):
    spec = read(dest/"spec.json")
    out = ROOT / plan["output"]
    seat = SIDES.index(spec["color"])
    clock = plan["safetyClock"] if spec["stage"]=="safety" else plan["clock"]
    commands = []
    for i,color in enumerate(SIDES):
        cmd = command(plan,"posterior" if seat==i else "reserve",spec[color+"Seed"],dest/(color+".jsonl"))
        commands.append(["env","FOW_OPENING_POSTERIOR="+str(out/"table.tsv"),*cmd] if seat==i else cmd)
    shared.save(dest/"receipt.json",dict(commands=commands,clock=clock,candidate=spec["color"]))
    events = []
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),patch.object(turn_isolation,"GroupControl",isolation.PreserveStops):
        bot = shared.limited_bot(shared.isolated_bot(referee.Bot,events),out/"slots",6,dest/"startup.jsonl")
        with patch.object(referee,"Bot",bot):
            game = referee.run_match(*commands,base=clock[0],increment=clock[1],match_id=spec["id"],
                                     white_name="posterior" if seat==0 else "submitted-v6",black_name="posterior" if seat==1 else "submitted-v6")
    write_gz(dest/"replay.json.gz",game)
    write_gz(dest/"isolation.json.gz",events)
    audit_replay(game,clock)
    sources = Counter()
    hits = []
    for i,color in enumerate(SIDES):
        file = dest/(color+".jsonl")
        rows = [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []
        moves = [frame["move"] for frame in game["frames"][i+1::2]]
        assert len(moves)-1<=len(rows)<=len(moves)+int(game.get("failedSide")==color)
        n = min(len(moves),len(rows))
        assert [r["move"] for r in rows[:n]]==moves[:n]
        if i==seat:
            for row in rows:
                sources[row["decisionSource"]]+=1
                if row.get("openingKey"):
                    assert row["decision"]<=4 and 0<=row["openingBoardMass"]<=1.000001
                    hits.append([row["decision"],row["openingBoardMass"],row["openingMassMoved"]])
        else:
            assert all("openingKey" not in row for row in rows)
        if file.exists():
            shared.compress(file)
    score={"1-0":float(seat==0),"0-1":float(seat==1),"1/2-1/2":.5}[game["result"]]
    shared.save(dest/"score.json",dict(**spec,ok=True,points=score,failedSide=game.get("failedSide"),reason=game["reason"],
                    startupError="startup" in game["reason"].lower(),plies=len(game["frames"])-1,sources=sources,hits=hits))


def run(plan,path):
    if state()!=1:
        raise RuntimeError("Use the process-local THP-off launcher")
    for name,pin in (plan["remoteHashes"]|plan["hashes"]).items():
        if shared.sha(ROOT/name)!=pin:
            raise ValueError("Input hash mismatch: "+name)
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    (out/"table.tsv").write_bytes(plan["table"].encode())
    assert shared.sha(out/"table.tsv")==plan["tableHash"]
    binary = build(ROOT/plan["base"],out)
    check = out/"check"
    subprocess.run(["c++","-O2","-std=c++17","-pthread","-I",str(out/"sources"),
                    str(Path(__file__).with_name("check.cpp")),"-o",str(check)],check=True)
    subprocess.run([check],check=True)
    parity = contracts.check_parity(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"])
    shared.save(out/"qualification.json",dict(defaultOff=parity,massChecks=True,binary=shared.sha(binary),
                check=shared.sha(check),opponent=shared.sha(ROOT/plan["reserveBrain"]),stockfish=shared.sha(ROOT/plan["stockfish"]),
                sources={f.name:shared.sha(f) for f in (out/"sources").iterdir() if f.is_file()}))
    allocation = shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes = allocation["lanes"]
    shared.bounded.LANES=lanes
    shared.save(out/"allocation.json",allocation)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()

    def worker(spec,lane):
        dest = out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),str(dest)],dest/"worker",lane,timeout=3600)
        if rec["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1400:])
        return read(dest/"score.json")

    def publish(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)

    for stage,pairs,first in (("safety",2,plan["safetySeed"]),("match",25,plan["firstSeed"])):
        tasks = replication.fixtures(dict(plan,pairs=pairs,firstSeed=first))
        for task in tasks:
            task["stage"]=stage
        assert len(tasks)==len({g["id"] for g in tasks})==pairs*2
        random.Random(first).shuffle(tasks)
        shared.save(out/(stage+"-fixtures.json"),tasks)
        rows=shared.schedule(tasks,lanes,worker,publish)
        if len(rows)!=len(tasks) or not all(r.get("ok") and not r["startupError"] for r in rows):
            raise RuntimeError("Infrastructure failure. Inspect closed.jsonl")
        wdl=[sum(r["points"]==x for r in rows) for x in (1,.5,0)]
        points=sum(r["points"] for r in rows)
        forfeits=sum(bool(r["failedSide"]) for r in rows)
        used=sum(any(h[2]>1e-9 for h in r["hits"]) for r in rows)
        interval=matrix.interval([sum(r["points"] for r in rows if r["seed"]==seed)/2 for seed in range(first,first+pairs)])
        shared.save(out/(stage+"-summary.json"),dict(games=len(rows),points=points,wdl=wdl,forfeits=forfeits,changedPriorGames=used,
                     scoreInterval=interval,targetMet=stage=="match" and points>=37.5 and forfeits==0))
        if stage=="safety" and (forfeits or used<1):
            raise RuntimeError("Safety or feature activation failed")


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            run(plan,path)

