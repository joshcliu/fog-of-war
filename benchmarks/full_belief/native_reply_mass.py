"""Build and verify the opt-in native next-reply calculation at a live belief endpoint."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from zipfile import ZipFile
import gzip
import hashlib
import os
import random
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from benchmarks.full_belief.reply_support import simple
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

HERE=Path(__file__).parent
DESIGN=HERE/"reply_mass_design.json"


def register():
    d=read(DESIGN);parent=read(ROOT/d["parent"])
    reference=ROOT/parent["output"]
    paths=[Path(__file__),DESIGN,HERE/"reply_mass.rs.inc",ROOT/d["parent"]]
    support=list(parent["hashes"])
    files={str(f.relative_to(ROOT)):sha(f) for f in paths}
    files.update({f:parent["hashes"][f] for f in support})
    remote=dict(parent["remoteHashes"])
    for f in (reference/"forecasts.json",reference/"seal.json",*(ROOT/d["source"]).rglob("*")):
        if f.is_file():remote[str(f.relative_to(ROOT))]=sha(f)
    save(ROOT/"benchmarks/plans"/(d["id"]+".json"),dict(id=d["id"],method=d,output="results/"+d["id"],hashes=files,remoteHashes=remote))


def build(p,work,out):
    crate=work/"crate";shutil.copytree(ROOT/p["method"]["source"],crate)
    source=crate/"src/bounded.rs"
    text=source.read_text();anchor="    fn get_by_index("
    assert text.count(anchor)==1
    source.write_text(text.replace(anchor,(HERE/"reply_mass.rs.inc").read_text()+anchor))
    env=dict(os.environ,CARGO_TARGET_DIR=str(work/"target"),PYO3_PYTHON=sys.executable,CARGO_BUILD_JOBS="6")
    if sys.platform=="linux":
        tool=ROOT/".build/misty-5ba2c31-v1"
        env.update(PATH=str(tool/"cargo/bin")+os.pathsep+env["PATH"],CARGO_HOME=str(tool/"cargo"),RUSTUP_HOME=str(tool/"rustup"))
        maturin=ROOT/".build/misty-system-allocator-v1/venv/bin/maturin"
    else:
        maturin=Path(sys.executable).parent/"maturin"
    with (out/"build.log").open("x") as log:
        subprocess.run([str(maturin),"build","--release","--offline","--locked","--interpreter",sys.executable,"--out",str(work/"wheels")],
                       cwd=crate,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=600)
    wheel,=(work/"wheels").glob("*.whl")
    with ZipFile(wheel) as z:z.extractall(work/"native")
    binary,=(work/"native/fow_rust").glob("*.so")
    save(out/"build.json",dict(wheel=sha(wheel),native=sha(binary),method=sha(HERE/"reply_mass.rs.inc"),crateSource=sha(source)))
    return work/"native"


def init(module):
    global BELIEF
    sys.path.insert(0,str(module))
    import fow_rust
    assert Path(fow_rust.__file__).resolve().is_relative_to(module)
    BELIEF=fow_rust.BoundedBelief


def encode(uci):
    move=chess.Move.from_uci(uci)
    return (move.from_square,move.to_square,move.promotion or 0)


def normalize(raw):
    n,ends,points=raw
    assert n and len(points)==len({m for m,v in points})
    dist={chess.Move(fr,to,promo or None).uci():v/n for (fr,to,promo),v in points}
    if ends:dist["terminal"]=ends/n
    assert abs(sum(dist.values())-1)<1e-9
    return dist


def equal(left,right):
    assert set(left)==set(right) and all(abs(left[k]-right[k])<1e-9 for k in left)


def check_special():
    fixtures=[("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1","e5d6"),
              ("4kr2/8/8/8/8/8/8/4K2R w K - 0 1","e1g1"),
              ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1","a7a8n"),
              ("4k3/8/8/8/8/8/b7/R3K3 w - - 0 1","a1a2"),
              ("4k3/8/8/8/8/8/8/4K3 w - - 99 1","e1f1"),
              ("4r2k/8/8/8/8/8/3K4/8 w - - 0 1","d2e2")]
    for fen,uci in fixtures:
        native=BELIEF([fen],True,16,1);gen=native.stats()[5];mv=encode(uci)
        q=native.sampled_reply_mass
        equal(normalize(q(0,gen,[0],mv,.5)),simple([fen],chess.Move.from_uci(uci)))
        assert q(0,gen,[0],mv,0.)==(0,0,[]) and q(0,gen,[],mv,.5)==(0,0,[])
        for ep,g,indices,move in ((1,gen,[0],mv),(0,gen+1,[0],mv),(0,gen,[1],mv),(0,gen,[0],(70,0,0)),(0,gen,[0],(0,0,0))):
            try:q(ep,g,indices,move,.5)
            except (ValueError,IndexError):pass
            else:raise AssertionError("accepted invalid query")
    empty=BELIEF([],True,16,1);assert empty.sampled_reply_mass(0,empty.stats()[5],[],(4,5,0),.5)==(0,0,[])
    return len(fixtures)


def verify(task):
    c,truth,seed=task
    with gzip.open(ROOT/c["pool"],"rt") as stream:fens=stream.read().splitlines()
    rng=random.Random(hashlib.sha256(f"{seed}/{c['id']}/{c['ply']}".encode()).digest())
    indices=rng.sample(range(len(fens)),min(512,len(fens)))
    if not indices:return dict(id=c["id"],ply=c["ply"],n=0)
    native=BELIEF(fens, fens[0].split()[1]=="w",262144,1)
    assert native.size()==len(fens) and native.get_by_index(indices)==[fens[i] for i in indices]
    stats=native.stats();gen=stats[5];end=native.endpoint();mv=encode(c["own"])
    query=native.sampled_reply_mass
    times=[]
    for _ in range(3):
        started=time.perf_counter_ns()
        full=query(end,gen,indices,mv,1.)
        pred=normalize(full)
        times.append((time.perf_counter_ns()-started)/1e6)
        assert full[0]==len(indices)
        equal(pred,truth["predictions"]["cheap512"])
    h=len(indices)//2
    first=query(end,gen,indices[:h],mv,1.)
    rest=query(end,gen,indices[h:],mv,1.)
    sums=dict(first[2])
    for k,v in rest[2]:sums[k]=sums.get(k,0.)+v
    stitched=(first[0]+rest[0],first[1]+rest[1],list(sums.items()))
    equal(normalize(stitched),pred)
    # If interrupted mid-sample, the reported count must identify the exact prefix.
    limited=query(end,gen,indices,mv,.0004)
    if limited[0]:
        equal(normalize(limited),normalize(query(end,gen,indices[:limited[0]],mv,1.)))
    assert native.stats()==stats and native.endpoint()==end
    return dict(id=c["id"],ply=c["ply"],matched=c["matched"],size=len(fens),indices=len(indices),ms=times,
                medianMs=float(np.median(times)),partialCount=limited[0],replies=len(pred))


def run(path):
    p=read(path);name=p["id"];out=ROOT/p["output"];work=ROOT/".build"/name
    with compute_slot(name):
        out.mkdir(exist_ok=False);work.mkdir(exist_ok=False);save(out/"protocol.json",p)
        try:
            assert all(sha(ROOT/f)==h for f,h in {**p["hashes"],**p["remoteHashes"]}.items())
            module=build(p,work,out);init(module)
            special=check_special()
            parent=read(ROOT/p["method"]["parent"]);frozen=ROOT/parent["output"]
            assert sha(frozen/"forecasts.json")==read(frozen/"seal.json")["forecasts"]
            forecasts={(r["id"],r["ply"]):r for r in read(frozen/"forecasts.json")}
            cases=read(ROOT/parent["inputs"])["cases"]
            lanes=sorted(os.sched_getaffinity(0)); workers=min(12,len(lanes))
            save(out/"hardware.json",dict(workerAffinity=lanes,workers=workers,gpus=0,load=os.getloadavg()))
            with ProcessPoolExecutor(workers,initializer=init,initargs=(module,)) as pool:
                tasks=[(c,forecasts[c["id"],c["ply"]],parent["method"]["seed"]) for c in sorted(cases,key=lambda c:-c["size"])]
                rows=list(pool.map(verify,tasks))
            save(out/"cases.json",rows)
            ms=[r["medianMs"] for r in rows if r.get("size",0)>512]
            p50,p95=np.quantile(ms,[.5,.95]).tolist()
            save(out/"review.json",dict(passed=p95<120,total=len(rows),large=len(ms),p50Ms=p50,p95Ms=p95,
                                        partial=sum(0<r.get("partialCount",0)<r.get("indices",0) for r in rows),
                                        special=special,cases=sha(out/"cases.json"),build=sha(out/"build.json")))
            print(read(out/"review.json"),flush=True)
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)));raise


if __name__=="__main__":
    if sys.argv[1]=="register":register()
    else:run(Path(sys.argv[1]))
