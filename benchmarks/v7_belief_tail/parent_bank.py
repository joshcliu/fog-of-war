"""Compare always retaining all precompression parents with the ordinary v7 reserve."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_belief_tail.engine_study import digest, lanes, replace_once, save
from benchmarks.compute_slot import compute_slot

PLAN=HERE/"parent-bank-protocol.json"


def build(out,p):
    path=ROOT/p["frozen"]
    assert digest(path)==p["frozenSha"]
    source=replace_once(path.read_text(),'extern "C" {','static bool packingEnabled=false;\nstatic void captureParents(const Pool&);\nextern "C" {')
    source=replace_once(source,'for(const auto& state:next)sample.offer(state);',
                        'if(packingEnabled)captureParents(pool);\n                for(const auto& state:next)sample.offer(state);')
    (out/"belief.cpp").write_text(source)
    for name,expected in p["sourceParts"].items():
        origin=path.with_name(name)
        assert digest(origin)==expected
        code=origin.read_text()
        if name=="deep.hpp":
            # Same cursor supports vector-backed and packed pools through indexed reads.
            code=replace_once(code,"template<class History> void sync(const Pool& p",
                             "template<class History,class Boards> void sync(const Boards& p")
            code=replace_once(code,"template<class History> std::vector<State> find(const Pool& p",
                             "template<class History,class Boards> std::vector<State> find(const Boards& p")
        (out/name).write_text(code)
    shutil.copy(HERE.parent/"v6_compact_reserve/private_anchor.hpp",out/"private_anchor.hpp")
    shutil.copy(HERE/"parent_bank.cpp",out/"driver.cpp")
    exe=out/"recovery-probe"
    subprocess.run(["c++","-O3","-std=c++17","-Werror=return-type",out/"driver.cpp","-o",exe],check=True)
    return exe


def wire(c):
    folder=ROOT/c["folder"]
    trace=folder/(c["side"]+".jsonl.gz")
    assert all(digest(source)==c[key] for source,key in [(trace,"traceSha"),(folder/"spec.json","specSha"),(folder/"replay.json.gz","replaySha")])
    with gzip.open(folder/"replay.json.gz","rt") as f: frames=json.load(f)["frames"]
    with gzip.open(trace,"rt") as f: count=sum(1 for _ in f)
    last=min(c["turn"]+2,count)
    events=[];turn=0
    for ply,frame in enumerate(frames[:-1]):
        events.append(frame[c["side"]])
        if ply%2==int(c["side"]=="black"):
            turn+=1
            if turn==c["turn"]:events.append("recover")
            elif turn>c["turn"]:events.append("grade")
            if turn==last:break
            events.append("next")
            events.append("move "+frames[ply+1]["move"])
    if turn!=last:raise ValueError("Missing historical follow-up")
    return "\n".join(events)+"\n",last-c["turn"]


def one(out,c,cpu):
    dest=out/Path(c["folder"]).name
    dest.mkdir()
    events,expected=wire(c)
    arms={}
    for mode in c["order"]:
        proc=subprocess.run(["taskset","-c",str(cpu),"prlimit","--as="+str(6*1024**3),"--",
              out/"recovery-probe",mode,c["side"],str(c["seed"]),str(c["bank"])],
              input=events,text=True,capture_output=True,timeout=1500)
        (dest/(mode+".log")).write_text(proc.stderr)
        if proc.returncode:raise RuntimeError(f"{dest.name}: "+proc.stderr[-350:])
        r=json.loads(proc.stdout)
        if (r['turn'],r['overflows'],len(r['follow']))!=(c['turn'],c['overflows'],expected):
            raise ValueError("Recorded first exhaustion or follow-up drift")
        arms[mode]=r
        save(dest/(mode+".json"),r)
        print(dest.name,mode,r['returned'],r['follow'],flush=True)
    return dict(case=c,cpu=cpu,arms=arms)


def summary(rows):
    def persistent(a):
        return len(a["follow"])==2 and a["follow"][1]>0
    comparable=[r for r in rows if len(r["arms"]["current"]["follow"])==2]
    def changed(r):
        return int(persistent(r["arms"]["allParents"]))-int(persistent(r["arms"]["current"]))
    gains=sum(changed(r)==1 for r in comparable)
    losses=sum(changed(r)==-1 for r in comparable)
    repro=sum(bool(r["arms"]["current"]["returned"])==r["case"]["historicalRecovery"] for r in rows)
    pack=max(max(r["arms"]["allParents"]["packSeconds"]) for r in rows)
    size=max(r["arms"]["allParents"]["retainedBytes"] for r in rows)
    return dict(origins=len(rows),historicalReproduced=repro,withTwoLaterDecisions=len(comparable),
        currentRecoveries=sum(bool(r["arms"]["current"]["returned"]) for r in rows),
        candidateRecoveries=sum(bool(r["arms"]["allParents"]["returned"]) for r in rows),
        currentPersistent=sum(persistent(r["arms"]["current"]) for r in comparable),
        candidatePersistent=sum(persistent(r["arms"]["allParents"]) for r in comparable),
        newPersistent=gains,lostPersistent=losses,maxPackingSeconds=pack,extraPeakPayloadMiB=size/2**20,
        maxRecoveryOvershootSeconds=max(a["recoverySeconds"]-a["allowance"] for r in rows for a in r["arms"].values()),
        qualified=repro>=10 and gains>=2 and losses==0 and pack<=1 and size<=96*2**20)


def main():
    p=json.loads(PLAN.read_bytes())
    with compute_slot(p['id']):
        pins=json.loads((HERE/"parent-bank-pins.json").read_bytes())["hashes"]
        if any(digest(ROOT/n)!=v for n,v in pins.items()):raise ValueError("Input pin changed")
        out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False)
        shutil.copy(PLAN,out/"protocol.json");shutil.copy(HERE/"parent-bank-pins.json",out/"pins.json")
        exe=build(out,p)
        cpus=lanes(len(p["cases"]))
        save(out/"build.json",dict(binary=digest(exe),lanes=cpus,load=os.getloadavg()))
        def lane(i,cpu):
            for idx in range(i,len(p["cases"]),len(cpus)):
                c=p["cases"][idx]
                row=one(out,c,cpu)
                save(out/Path(c["folder"]).name/"result.json",row)
        with ThreadPoolExecutor(max_workers=len(cpus)) as workers:
            list(workers.map(lane,range(len(cpus)),cpus))
        rows=[json.loads((out/Path(c["folder"]).name/"result.json").read_bytes()) for c in p["cases"]]
        result=summary(rows);save(out/"result.json",result);print(json.dumps(result),flush=True)
if __name__=="__main__":main()
