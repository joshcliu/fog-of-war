"""A single frozen tactical arm, 100 paired seeds against submitted v6."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_tactical_sampler import games


def audit(plan, roster, out):
    scores = defaultdict(dict)
    wdl, forfeits = Counter(), Counter()
    changed = 0
    for spec in roster:
        dest = out/"match"/spec["id"]
        assert games.read(dest/"spec.json") == spec
        row = games.read(dest/"score.json")
        receipt = games.read(dest/"receipt.json")
        with gzip.open(dest/"replay.json.gz","rt") as stream:
            replay = json.load(stream)
        assert receipt["clock"] == plan["clock"] and row["forfeit"] == replay.get("failedSide")
        color = spec["color"]
        for name, cmd in zip(("white","black"),receipt["commands"],strict=True):
            focal = name==color
            assert int(cmd[cmd.index("--seed")+1]) == spec[name+"Seed"]
            assert ("FOW_TACTICAL32=tactical" in cmd) == focal
            assert Path(cmd[cmd.index("--brain")+1]) == (out/"brain" if focal else ROOT/plan["reserveBrain"])
            assert Path(cmd[cmd.index("--engine")+1]) == ROOT/plan["stockfish"]
            assert int(cmd[cmd.index("--rounds")+1])==0
        winner = {"1-0":"white","0-1":"black","1/2-1/2":None}[replay["result"]]
        score = .5 if winner is None else int(winner==color)
        assert score==row["points"] and color not in scores[spec["seed"]]
        scores[spec["seed"]][color]=score
        wdl[{1:"wins",.5:"draws",0:"losses"}[score]]+=1
        if row["forfeit"]:
            forfeits["tactical" if row["forfeit"]==color else "opponent"]+=1
        changed+=row["diagnostics"]["changed"]
    assert len(scores)==100 and all(set(c)=={"white","black"} for c in scores.values())
    by_color={color:sum(pair[color] for pair in scores.values()) for color in ("white","black")}
    total=sum(by_color.values())
    return dict(status="complete", games=200, points=total, target=plan["target"], byColor=by_color,
                wdl=wdl, forfeits=forfeits, decisionsWithSwaps=changed,
                score=games.interval([sum(pair.values())/2 for pair in scores.values()]),
                reachedCutoff=total>=plan["target"],
                disposition="retain for comparison" if total>=plan["target"] else "shelve tactical sampler")


def run(path):
    p = games.read(path)
    assert games.state()==1 and p["pairs"]==100 and p["target"]==120 and p["arms"]==["tactical"]
    assert p["clock"]==[180,2]
    shared=games.shared
    pins=p["hashes"] | p["remoteHashes"]
    for name,digest in pins.items():
        if shared.sha(ROOT/name)!=digest: raise RuntimeError("input changed: "+name)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    parent=ROOT/p["frozenExperiment"]
    files=("brain","model/0.npz","model/1.npz")
    for name in files:
        (out/name).parent.mkdir(exist_ok=True)
        shutil.copy2(parent/name,out/name)
        assert shared.sha(out/name)==pins[str((parent/name).relative_to(ROOT))]
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc)
    lanes=shared.bounded.LANES=alloc["lanes"]
    assert len(lanes)>=2
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()
    roster=games.fixtures(p)
    for row in roster:row.update(workers=0)
    random.Random(p["firstSeed"]).shuffle(roster)
    assert len(roster)==len({r["id"] for r in roster})==200
    shared.save(out/"match-roster.json",roster)
    def worker(spec,lane):
        dest=out/"match"/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        proc=shared.bounded.run_logged([sys.executable,"-Bu",games.__file__,path,dest],dest/"worker",lane)
        if proc["returncode"]:
            raise RuntimeError(spec["id"]+" "+(dest/"worker/stderr.txt").read_text()[-1200:])
        return dict(ok=True,row=games.read(dest/"score.json"))
    progress=dict(games=0,expectedGames=200,points=0,wins=0,draws=0,losses=0,failures=0,partial=True)
    def publish(receipt):
        with (out/"match-closed.jsonl").open("a") as stream:
            print(json.dumps(receipt),file=stream)
        if receipt["ok"]:
            row=receipt["row"]
            progress["games"]+=1
            progress["points"]+=row["points"]
            progress[{1:"wins",.5:"draws",0:"losses"}[row["points"]]]+=1
            progress["failures"]+=bool(row["forfeit"])
            progress["partial"]=progress["games"]!=200
            temp=out/"progress.tmp"
            shared.save(temp,dict(stages={"screen":progress}))
            temp.replace(out/"progress.json")
            if progress["games"]%10==0:print(json.dumps(progress),flush=True)
    closed=shared.schedule(roster,lanes,worker,publish)
    if len(closed)!=200 or any(not r["ok"] for r in closed):
        raise RuntimeError("incomplete roster; inspect match-closed.jsonl")
    result=audit(p,roster,out)
    assert result["points"]==progress["points"] and sum(result["forfeits"].values())==progress["failures"]
    for name in files:assert shared.sha(out/name)==pins[str((parent/name).relative_to(ROOT))]
    assert all(shared.sha(ROOT/f)==digest for f,digest in pins.items())
    shared.save(out/"result.json",result)
    print(json.dumps(result),flush=True)


if __name__=="__main__":
    with compute_slot("200 fresh tactical-only games against submitted v6"):
        run(Path(sys.argv[1]).resolve())
