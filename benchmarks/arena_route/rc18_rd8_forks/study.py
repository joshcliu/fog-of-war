"""Reserve free CPU lanes, validate, then evaluate a single immutable batch."""
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import random
import runpy
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
BASE=Path("/mnt/md0/jcliu/fow-arena-route")
sys.path.insert(0,str(BASE/"runs/rc13-clock-validation-20261130-v1/capacity"))
from capacity import available,trial
score=runpy.run_path(str(HERE/"grade.py"))["score"]

P=json.loads((HERE/"protocol.json").read_text())

def put(path,value):
    stage=path.with_suffix(".writing")
    with stage.open("x") as out:json.dump(value,out,indent=2)
    os.replace(stage,path)

def launch(slot,cmd,dest):
    lane,handles=slot
    with (dest/"worker.log").open("x") as out:
        return subprocess.Popen(["taskset","-c",",".join(map(str,lane)),"prlimit","--as=8589934592","--",
            "timeout","--kill-after=8s","60m",str(trial.PY),"-Bu",HERE/"lab.py",*map(str,cmd)],
            stdout=out,stderr=subprocess.STDOUT,pass_fds=tuple(h.fileno() for h in handles),cwd=HERE)

def run():
    assert not any(k.startswith("FOW_") for k in os.environ)
    for k,digest in json.loads((HERE/"manifest.json").read_text()).items():
        assert hashlib.sha256((HERE/k).read_bytes()).hexdigest()==digest, k
    for k,digest in (("ranking.json","rankingSHA256"),("roots.tsv","rootTSVSHA256")):
        assert hashlib.sha256((HERE/k).read_bytes()).hexdigest()==P[digest]
    assert json.loads((HERE/"ranking.json").read_text())["alternative"]==P["moves"]["rg1"]
    assert (HERE/"started.json").exists() is False
    put(HERE/"started.json",dict(pid=os.getpid(),time=time.time()))
    slots=[]; active={}; done=[]; failures=[]; remaining=deque()
    try:
        while not slots:
            put(HERE/"progress.json",dict(stage="awaiting an idle build lane",verifiedPairs=0))
            slots=available(1,[])
            if not slots:time.sleep(30)
        for stage in ("validate","build","fixture"):
            dest=HERE/stage;dest.mkdir()
            put(HERE/"progress.json",dict(stage=stage,verifiedPairs=0,lanes=[slots[0][0]]))
            args=[stage] if stage!="fixture" else [stage,1,4159995001,dest]
            if launch(slots[0],args,dest).wait(): raise RuntimeError((stage,"failed",str(dest/"worker.log")))
        panel=json.loads((HERE/"panel.json").read_text())
        ordered=[(b["id"],seed) for seed in P["seeds"] for b in panel]
        random.Random(833017).shuffle(ordered)
        remaining.extend(ordered)
        next_poll=0.;(HERE/"pairs").mkdir()
        while remaining or active:
            for i,(proc,dest) in list(active.items()):
                if proc.poll() is None: continue
                del active[i]
                if proc.returncode or not (dest/"result.json").exists():failures.append(dest.name)
                else:
                    result=json.loads((dest/"result.json").read_text())
                    done.append(result)
                    with (HERE/"closed.jsonl").open("a") as f: print(json.dumps(result),file=f)
                    if any(x["ending"]["failedSide"] is not None for x in result["arms"].values()):failures.append(dest.name)
                if failures:remaining.clear()
            if remaining and len(slots)<P["maxLanes"] and time.monotonic()>=next_poll:
                slots.extend(available(P["maxLanes"]-len(slots), [c for lane,_ in slots for c in lane]))
                next_poll=time.monotonic()+45
            for i,slot in enumerate(slots):
                if i in active or not remaining: continue
                board,seed=remaining.popleft();d=HERE/"pairs"/f"board{board:02}-s{seed}";d.mkdir()
                active[i]=launch(slot,["fork",board,seed,d],d),d
            put(HERE/"progress.json",dict(stage="forks" if not failures else "draining after error",verifiedPairs=len(done),
                active=len(active),queued=len(remaining),failures=failures,lanes=[s[0] for s in slots],at=time.time()))
            if remaining or active:time.sleep(10)
        if failures:raise RuntimeError(("forks stopped",failures))
        put(HERE/"decision.json",score(HERE))
        put(HERE/"progress.json",dict(stage="complete",verifiedPairs=len(done),branches=2*len(done),failures=[]))
    finally:
        for _,handles in slots:
            for h in handles:h.close()

if __name__=="__main__":
    try:run()
    except Exception as e:
        put(HERE/"error.json",dict(error=repr(e),at=time.time()));raise
