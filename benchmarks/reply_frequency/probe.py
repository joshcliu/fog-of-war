"""Qualify a frozen playing archive through the real protocol and paired private decisions."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.submission_composition.study import read, save, sha, unpack
from benchmarks.compute_slot import compute_slot
from benchmarks.reply_frequency.package import OUT, NAME, package
from referee import Bot, FowBoard, fow_moves, observation


def wire(payload, plan, out):
    receipts=[]
    for color in (True,False):
        board=FowBoard()
        metrics=out/("white.jsonl" if color else "black.jsonl")
        bot=Bot([str(ROOT/plan["python"]),"-I","-S","-B",str(payload/"launch.py"),"--seed",
                 str(plan["wireSeed"]+int(not color)),"--metrics",str(metrics)],color,180.,2.)
        clock=180.
        try:
            for ply in range(8):
                bot.observe(observation(board,color),ply)
                if board.turn==color:
                    move,elapsed=bot.move(clock)
                    assert 0 <= elapsed < clock
                    clock+=2-elapsed
                else:
                    move=min(m.uci() for m in fow_moves(board))
                assert move in {m.uci() for m in fow_moves(board)}
                board.push_uci(move)
        finally:
            bot.close()
        assert read(metrics.with_suffix(".launch.json"))["candidate"]==NAME
        rows=list(map(json.loads,metrics.read_text().splitlines()))
        assert len(rows)==4 and all(r["error"] is None and r["source"]=="search" for r in rows)
        receipts.append(dict(side="white" if color else "black",moves=[r["move"] for r in rows],clock=clock))
    save(out/"wire.json",receipts)


def run(plan_path):
    p=read(plan_path)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    pins={**p["remoteHashes"],**p["hashes"]}
    for path,known in pins.items():
        assert sha(ROOT/path)==known,path
    assert package()==p["archiveSha256"]
    a=out/"parent"
    b=out/"candidate"
    unpack(ROOT/p["parent"],a,pins[p["parent"]])
    unpack(OUT,b,p["archiveSha256"])
    wire(b,p,out)
    def evaluate(spec):
        records=[]
        for arm,payload in [("parent",a),("weighted",b)]:
            dest=out/f"case-{spec['index']:02}-{arm}.json"
            with dest.with_suffix(".log").open("x") as log:
                subprocess.run([str(ROOT/p["python"]),"-I","-B",str(Path(__file__).with_name("probe_actor.py")),
                               str(payload),str(ROOT/spec["path"]),arm,str(dest)],cwd=ROOT,
                               stdout=log,stderr=subprocess.STDOUT,timeout=200,check=True)
            records.append(read(dest))
        parent,candidate=records
        assert parent["digest"]==candidate["digest"] and parent["predecessorDigest"]==candidate["predecessorDigest"]
        assert parent["roots"]==candidate["roots"] and parent["predecessorRoots"]==candidate["predecessorRoots"]
        assert all(r["iterations"]>0 and r["elapsed"]<r["budget"]+.35 for r in records)
        note=candidate["prior"]
        if note:
            assert note["digest"]==candidate["digest"] and abs(sum(note["alpha"])-1)<1.e-9
            assert len(note["mass"])==len(set(note["roots"]))==len(candidate["roots"])
            assert min(note["mass"]) >= .25/len(note["mass"]) - 1.e-10
        return dict(index=spec["index"],game=spec["game"],dev=spec["dev"],moveA=parent["move"],moveB=candidate["move"],
                    nonuniform=bool(note and max(note["mass"])-min(note["mass"])>1.e-6),secondsPrior=note and note["seconds"])
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(evaluate,p["cases"]))
    new=[r for r in results if not r["dev"]]
    changes=sum(r["moveA"]!=r["moveB"] for r in new if r["nonuniform"])
    coverage=sum(r["nonuniform"] for r in new)
    passed=(results[0]["nonuniform"] and coverage>=6 and changes>=2)
    assert all(sha(ROOT/name)==h for name,h in pins.items())
    save(out/"matching.json",dict(cases=results,covered=coverage,changes=changes,passed=passed,
                                 archive=p["archiveSha256"],identicalInputs=True))
    print(coverage,changes,passed)


if __name__=="__main__":
    with compute_slot("qualify compiled Reply Reach at equal search work and both wire colors"):
        run(Path(sys.argv[1]))
