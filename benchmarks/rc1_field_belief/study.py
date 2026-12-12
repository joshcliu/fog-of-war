"""Replay arena games with the submitted belief implementation and separately grade support."""
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread, Timer
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock import study as shared
from benchmarks.submission_composition.study import read,save,sha
HERE=Path(__file__).resolve().parent


def wire(case):
    turns=case["turns"]
    selected = {len(turns)//2, len(turns)-2, len(turns)-3}
    parts=[]
    for i,t in enumerate(turns):
        parts.extend(t["views"])
        query="all" if i==len(turns)-1 else t["move"] if i in selected else "-"
        parts.append("turn "+query)
        if i+1<len(turns):
            parts.append("move "+t["move"])
    return "\n".join(parts+["seal",""])


def run_seed(p,d,case,index):
    private=wire(case)
    arm=d/str(index);arm.mkdir()
    binary=ROOT/p["output"]/"probe"
    with (arm/"stderr.txt").open("x") as err, subprocess.Popen(
            [binary,case["side"],str(case["seeds"][index])],text=True,stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=err) as actor:
        def send_private():
            try:
                actor.stdin.write(private)
                actor.stdin.flush()
            except BrokenPipeError:
                pass
        sender=Thread(target=send_private,daemon=True)
        sender.start()
        watchdog=Timer(900,actor.kill)
        watchdog.daemon=True
        watchdog.start()
        with (arm/"private.txt").open("x") as out:
            for line in actor.stdout:
                out.write(line)
                if line=="SEALED\n":break
            else: raise RuntimeError((arm/"stderr.txt").read_text()[-900:])
        # Open the grade only after the private report is sealed. There are no further decisions.
        sender.join()
        digest=sha(arm/"private.txt")
        true_fen=read(ROOT/p["grades"])[case["id"]]
        actor.stdin.write(true_fen+"\n");actor.stdin.close()
        answer=actor.stdout.read().split()
        status=actor.wait();watchdog.cancel()
        assert status==0 and len(answer)==2 and answer[0]=="membership" and answer[1] in ("0","1")
    turns=[]
    for line in (arm/"private.txt").read_text().splitlines():
        terms=line.split()
        if terms[0]=="turn":
            _,t,n,overflow,elapsed=terms
            assert int(t)==len(turns)+1
            turns.append(dict(count=int(n),overflow=int(overflow),seconds=float(elapsed),actions={}))
        elif terms[0]=="action":
            _,t,move,e,a,s=terms; r=turns[-1]
            assert int(t)==len(turns) and 0<=int(e)<=r["count"] and 0<=int(s)<=int(a)<=r["count"]
            r["actions"][move]=[int(e),int(a),int(s)]
    assert len(turns)==len(case["turns"])
    assert int(answer[1]) or turns[-1]["overflow"]>0, "unpruned set omitted true board"
    record=dict(seed=case["seeds"][index],present=bool(int(answer[1])),turns=turns,privateSha256=digest)
    save(arm/"graded.json",record)
    return record


def run(path):
    p=read(path);out=ROOT/p["output"]
    if len(sys.argv)>2:
        d=Path(sys.argv[2]);case=read(d/"case.json")
        primary=run_seed(p,d,case,0)
        if primary["turns"][-1]["overflow"]:
            for idx in (1,2):run_seed(p,d,case,idx)
        return
    for f,h in (p["hashes"]|p["remoteHashes"]).items():assert sha(ROOT/f)==h,f
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    if "archiveMemberSource" in p:
        f=(ROOT/p["archiveMemberSource"]).read_bytes()
    else:
        with ZipFile(ROOT/p["package"]) as arc:
            f=arc.read("native/belief.cpp")
    (out/"belief.cpp").write_bytes(f)
    compiler=["c++","-std=c++17","-O3","-I",out,HERE/"probe.cpp","-o",out/"probe"]
    subprocess.run(compiler,check=True)
    save(out/"build.json",dict(binary=sha(out/"probe"),belief=sha(out/"belief.cpp"),probe=sha(HERE/"probe.cpp")))
    cases=read(ROOT/p["packets"]);assert len({c["id"] for c in cases})==len(cases)==50
    allocation=shared.hardware(p["resources"],32);save(out/"allocation.json",allocation)
    shared.bounded.LANES=allocation["lanes"]
    def one(case,lane):
        d=out/"games"/case["id"];d.mkdir(parents=True);save(d/"case.json",case)
        r=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=2700)
        if r["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1100:])
        hashes=[sha(f/"graded.json") for f in sorted(d.glob("[012]"))]
        return dict(ok=True,id=case["id"],arms=len(hashes),hashes=hashes)
    def log(r):
        with (out/"completed.jsonl").open("a") as f:print(json.dumps(r),file=f)
        print(r.get("id"),r.get("arms"),r.get("error",""),flush=True)
    rows=shared.schedule(cases,allocation["lanes"],one,log)
    save(out/"summary.json",dict(completed=len(rows),ok=all(r["ok"] for r in rows),arms=sum(r.get("arms",0) for r in rows)))
    assert len(rows)==50 and all(r["ok"] for r in rows)


if __name__=="__main__":run(Path(sys.argv[1]).resolve())
