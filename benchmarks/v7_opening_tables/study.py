"""Measure the size of an exhaustive private opening table, one complete depth at a time."""
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

from benchmarks.compute_slot import ROOT,compute_slot

HERE=Path(__file__).resolve().parent


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path,value):
    with path.open("x") as f:
        json.dump(value,f,indent=2)
        f.write("\n")


def run(plan_path,smoke=False):
    p=json.loads(plan_path.read_bytes())
    run_id=p["id"] if not smoke else "local-v7-opening-tables-contract-2026-11-22-v1"
    if not smoke and platform.system()!="Linux":
        raise RuntimeError("Registered full-depth census requires Linux")
    with compute_slot(run_id):
        out=ROOT/"results"/run_id
        out.mkdir()
        store=ROOT/".build"/run_id
        store.mkdir(parents=True)
        for name,h in p["hashes"].items():
            if sha(ROOT/name)!=h:raise RuntimeError("Pinned source differs: "+name)
        saved=ROOT/p["native"]
        shutil.copyfile(saved,store/"belief.cpp")
        subprocess.run(["c++","-O3","-std=c++17","-I",store,HERE/"census.cpp","-lz","-o",store/"census"],check=True)
        save(out/"manifest.json",dict(plan=sha(plan_path),native=sha(saved),binary=sha(store/"census"),
             platform=platform.platform(),store=str(store.relative_to(ROOT)),release=p["release"]))
        def level(d):
            path=store/f"decision-{d}.gz"
            result=subprocess.run([store/"census",str(d),path],text=True,capture_output=True,check=True)
            values=result.stdout.strip().split()
            fields=("lines","entries","boards","memberships","largest","views","edges","raw","rssPlatformUnits")
            r=dict(zip(fields,map(int,values[:-1]),strict=True))
            r.update(seconds=float(values[-1]),ply=d,seat="white" if d%2==0 else "black",compressed=path.stat().st_size,
                     sha256=sha(path))
            with gzip.open(path,"rb") as f:
                assert f.read(5)==b"FOWB1"
                length=5
                while chunk:=f.read(1<<20):length+=len(chunk)
            assert length==r["raw"] and r["memberships"]<=r["lines"] and r["boards"]<=r["memberships"]
            if d<4:
                assert (r["lines"],r["entries"],r["largest"])==[(1,1,1),(20,1,20),(400,62,20),(8902,527,386)][d]
            save(out/f"ply-{d}.json",r)
            return r
        with ThreadPoolExecutor(max_workers=3) as pool:
            levels=list(pool.map(level,range(4 if smoke else 6)))
        archive_compressed=p["compressedV7"]
        archive_expanded=p["expandedV7"]
        allowed=[]
        for d in range(len(levels)):
            size=sum(r["compressed"] for r in levels[:d+1])
            # A book shipped as .gz occupies its compressed size after archive extraction.
            # Also require room for the decoded packed table if it is fully materialized.
            decoded=sum(r["raw"] for r in levels[:d+1])
            if size<=32*2**20 and size+archive_compressed+4096<128*2**20 and decoded+archive_expanded<512*2**20:allowed.append(d)
        save(out/"result.json",dict(levels=levels,largestDepthInBudget=max(allowed,default=None),
             scope="Capacity measurement of complete membership sets. Live native ordering, loading cost, full archive and search parity remain to be tested."))


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(),"--smoke" in sys.argv[2:])
