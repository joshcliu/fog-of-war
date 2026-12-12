"""Ask frozen v7 for advice at the recorded clocks, then acknowledge the historical move."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve import player
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_streamed_search import matches


def read(path):
    return json.loads(path.read_bytes())


def make_adapter(out):
    src = Path(player.__file__).read_text()
    needle = "            if metrics:print(json.dumps(row,separators=(',',':')),file=metrics,flush=True)"
    assert src.count(needle) == 1
    src = src.replace(needle,needle + """
            acknowledgement = input().split()
            if len(acknowledgement) != 2 or acknowledgement[0] != "commit":
                raise ValueError("Expected the past move after emitting the recommendation")
            actual = acknowledgement[1]
""")
    path = out/"study-player.py"
    compile(src, str(path), "exec")
    path.write_text(src)


def play(plan, folder):
    spec = read(folder/"spec.json")
    out = ROOT/plan["output"]
    source = read(ROOT/plan["wire"])[spec["id"]]
    side = source["side"]
    frozen = ROOT/plan["frozenExperiment"]
    log = folder/"native.jsonl"
    args = command(dict(plan,output=plan["frozenExperiment"]),"candidate",source["seed"],log)
    args[args.index(str(Path(player.__file__)))] = str(out/"study-player.py")
    argv = ["env","FOW_TACTICAL32=tactical","FOW_STREAMED_SEARCH=0","FOW_PRIOR_MODEL="+str(frozen/"model"),
            "FOW_PRIOR_SCRIPT="+str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
            "FOW_PRIOR_PYTHON="+str(ROOT/plan["modelPython"]),
            "OMP_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1",*args]
    shared.save(folder/"receipt.json",dict(argv=argv,side=side,privateSeed=source["seed"],
                thp=state(),interpreter=sys.executable,affinity=sorted(os.sched_getaffinity(0))))
    turns = source["turns"][:spec["turns"]]
    bot_type = shared.limited_bot(matches.referee.Bot,out/"slots",6,folder/"startup.jsonl")
    bot = bot_type(argv,side=="white",180,2)
    answers=[]
    try:
        for turn in turns:
            for view in turn["views"]:
                assert len(view)==64
                bot.observe(view,turn["ply"])
            choice,elapsed = bot.move(turn["clock"])
            answers.append(dict(ply=turn["ply"],move=choice,seconds=elapsed))
            bot.send("commit "+turn["committed"])
        deadline = time.monotonic()+3
        while time.monotonic()<deadline:
            if log.exists() and len(log.read_text().splitlines()) == len(turns):
                break
            time.sleep(.01)
    finally:
        bot.close()
    rows=[json.loads(l) for l in log.read_text().splitlines()]
    assert len(rows)==len(turns)==len(answers)
    for i,(row,answer) in enumerate(zip(rows,answers)):
        assert row["decision"]==i+1 and row["move"]==answer["move"]
        if row["decisionSource"]=="search":
            assert row["tacticalEnabled"]
    shared.save(folder/"accepted.json",answers)
    return dict(turns=len(answers),search=sum(r["decisionSource"]=="search" for r in rows))


def run(plan,path):
    if state()!=1 or os.path.abspath(sys.executable)!=str(ROOT/".build/misty-system-allocator-v1/venv/bin/python"):
        raise RuntimeError("Incorrect Linux runtime for the frozen release")
    for name,digest in (plan["remoteHashes"]|plan["hashes"]).items():
        assert shared.sha(ROOT/name)==digest,name
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shared.save(out/"protocol.json",plan)
    make_adapter(out)
    allocation=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",allocation)
    lanes=shared.bounded.LANES=allocation["lanes"]
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    wires=read(ROOT/plan["wire"])
    for stage in ("preflight","histories"):
        specs=[dict(id=gid,turns=len(w["turns"])) for gid,w in sorted(wires.items())]
        if stage=="preflight":
            specs=[dict(id=next(s["id"] for s in specs if wires[s["id"]]["side"]==side),turns=3) for side in ("white","black")]
        def worker(spec,lane):
            folder=out/stage/spec["id"]
            folder.mkdir(parents=True,exist_ok=False)
            shared.save(folder/"spec.json",spec)
            execution=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,folder],folder/"worker",lane,timeout=1800)
            if execution["returncode"]:
                raise RuntimeError((folder/"worker/stderr.txt").read_text()[-1800:])
            return dict(ok=True,id=spec["id"],stats=read(folder/"stats.json"))
        def publish(row):
            with (out/(stage+"-closed.jsonl")).open("a") as f:
                print(json.dumps(row),file=f)
        reports=shared.schedule(specs,lanes,worker,publish)
        complete=len(reports)==len(specs) and all(row["ok"] for row in reports)
        shared.save(out/"result.json",dict(stage=stage,complete=complete,returned=len(reports),expected=len(specs),
                    errors=[r for r in reports if not r["ok"]],totalTurns=sum(r["stats"]["turns"] for r in reports if r["ok"])))
        if not complete:
            raise RuntimeError("Replay stage failed; see preserved worker records")


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==3:
        folder=Path(sys.argv[2])
        shared.save(folder/"stats.json",play(plan,folder))
    else:
        with compute_slot("Replay Greek Gift opponents' authentic private histories through frozen v7"):
            run(plan,path)
