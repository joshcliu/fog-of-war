"""Reconstruct the same private decisions with a broader draw from the submitted belief."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.paper_clock import study as shared
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_contingent_escape.reconstruct import table
from benchmarks.v6_contingent_escape.fork_panel import grade_choices


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def child(p, job, folder, out):
    record=read(folder/"decision.json")
    assert job["decisionHash"]==sha(folder/"decision.json")
    native=record["row"]
    enroll=read(folder/"enrollment.json")
    if isinstance(enroll,list): enroll=enroll[-1]
    side=job["side"]
    private_seed=enroll["seed"]+1000000*side
    assert enroll["ply"]==record["ply"] and "reason" not in enroll
    moves=iter(record["ownMoves"])
    commands=[]
    banks=0
    for token in record["privateWire"]:
        if len(token)==64 and set(token)<=set("?-QKRBNPqkrbnp"):
            commands.append("view "+token)
        else:
            assert float(token)>0
            commands.append("turn "+token);banks+=1
            actual=next(moves,None)
            if actual is not None: commands.append("move "+actual)
    assert banks==len(record["ownMoves"])+1 and next(moves,None) is None
    salt=int(hashlib.sha256((job["folder"]+" independent64v1").encode()).hexdigest()[:16],16)
    commands.append(f"query {record['ply']} {salt}")
    begin=time.monotonic()
    lines=subprocess.check_output([out/"pool","black" if side else "white",str(private_seed)],
                                  input="\n".join(commands)+"\n",text=True).splitlines()
    header=lines.pop(0).split()
    assert header[:2]==["Q",str(record["ply"])]
    n,k,over,restored=map(int,header[2:])
    if (n,over,restored)!=(native["positions"],native["overflowUpdates"],native["reserveSuccesses"]):
        raise ValueError(f"belief receipt mismatch: {(n,over,restored)} vs {(native['positions'],native['overflowUpdates'],native['reserveSuccesses'])}")
    assert k==len(lines)==min(64,n) and k>0
    actions=job["moves"];assert actions==[native["move"],native["pairAlternative"]]
    sig=hashlib.sha256("\n".join(lines).encode()).hexdigest()
    record=table(out/"probe",lines,actions)
    extras=[]
    for m,v in zip(actions,job["values"]):
        r=record["actions"][m]
        extras.append((1+v)*(r["failedUnderPlan"]-r["immediate"])/k)
    margin=extras[0]-extras[1]-max(0.,job["values"][0]-job["values"][1])
    return dict(**(job|record),pool=n,sample=k,seed=salt,fensSHA256=sig,drawDistinctFens=len(set(lines)),
                originalSwitch=job["switch"],independentPenalties=extras,independentMargin=margin,
                audited=True,totalSeconds=time.monotonic()-begin) | dict(penalties=extras,margin=margin,switch=margin>.02)


def run(p,path,out):
    for name,h in (p["hashes"]|p["remoteHashes"]).items():
        assert sha(ROOT/name)==h,name
    out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    src=(ROOT/"benchmarks/v6_invisible_forks/pool.cpp").read_text()
    for old,new in (("describe(pool.states[i],first); first=false;",'std::cout << to_fen(pool.states[i]) << "\\n";'),
                    ("std::min(n,size_t(512))","std::min(n,size_t(64))")):
        assert src.count(old)==1
        src=src.replace(old,new)
    (out/"pool.cpp").write_text(src)
    for cpp,exe in ((out/"pool.cpp","pool"),(Path(__file__).with_name("probe.cpp"),"probe")):
        subprocess.run(["c++","-O3","-std=c++17","-I",p["base"],cpp,"-o",out/exe],check=True)
    shared.save(out/"build.json",{k:sha(out/k) for k in ("pool.cpp","pool","probe")})
    rows=read(p["roster"])
    allocation=shared.hardware(p["resources"],len(rows))
    shared.save(out/"allocation.json",allocation)
    lanes=shared.bounded.LANES=allocation["lanes"]
    def worker(index,lane):
        dest=out/f"origin-{index:03}"
        run=shared.bounded.run_logged([sys.executable,"-Bu",str(Path(__file__).resolve()),str(path),str(index)],
                                      dest,lane,timeout=480)
        if run["returncode"]:
            return dict(index=index,ok=True,error=(dest/"stderr.txt").read_text()[-550:])
        return dict(index=index,ok=True)
    def publish(row):
        with (out/"closed.jsonl").open("a") as f: print(json.dumps(row),file=f)
    completed=shared.schedule(list(range(len(rows))),lanes,worker,publish)
    assert len(completed)==len(rows)==216
    errors={r["index"]:r["error"] for r in completed if r.get("error")}
    scored=[]
    for i,old in enumerate(rows):
        if i in errors:
            scored.append(dict(old,audited=False,error=errors[i],switch=False))
        else:scored.append(read(out/f"origin-{i:03}/answer.json"))
    sealed=out/"sealed-choices.json"
    shared.save(sealed,scored)
    for folder,pin in p["terminalBundles"].items():
        assert bundle(Path(folder))==pin,folder
    grade_choices(sealed)
    result=read(out/"summary.json")
    result["eligibleForPlaying"]=result["qualified"] and not errors
    result["invalidEndpoints"]=len(errors)
    result["validAdditionalRisk"]=sum(any(x>0 for x in r["penalties"]) for r in scored if r["audited"])
    shared.save(out/"result.json",result)
    print(json.dumps(result),flush=True)


def bundle(folder):
    files=["enrollment.json","prefix.json.gz","spec.json"]
    for i in range(4):
        files.extend([f"pair-{i}.json",f"r{i}-a.json.gz",f"r{i}-b.json.gz"])
    return hashlib.sha256("".join(sha(folder/n) for n in files).encode()).hexdigest()


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=read(path);out=ROOT/p["output"]
    if len(sys.argv)>2:
        i=int(sys.argv[2]);j=read(p["roster"])[i]
        shared.save(out/f"origin-{i:03}/answer.json",child(p,j,Path(j["folder"]),out))
    else:
        with compute_slot(p["id"]):run(p,path,out)
