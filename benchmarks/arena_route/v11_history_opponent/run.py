#!/usr/bin/env python3
"""Run once in a fresh results directory on a leased Sketch5 GPU and four cores."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

HERE=Path(__file__).resolve().parent

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""):
            h.update(chunk)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("archive","release","train-games","future-games","out"):
        p.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    protocol=json.loads((HERE/"protocol.json").read_text())
    root=args.release.resolve(); out=args.out.resolve()
    if out.exists():
        raise RuntimeError(f"Refusing to overwrite an existing result at {out}")
    for file,k in [(args.archive,"stock_zip"),(args.train_games,"train_archive"),(args.future_games,"future_archive")]:
        if sha(file)!=protocol[k]:
            raise ValueError("SHA-256 differs from registered "+k)
    with zipfile.ZipFile(args.archive) as z:
        members=["bin/stockfish14","model/policy.bin","model/book.bin"]+[n for n in z.namelist() if n.startswith("native/") and not n.endswith("/")]
        for n in members:
            if sha(root/n)!=hashlib.sha256(z.read(n)).hexdigest():
                raise ValueError("Frozen extracted member mismatch: "+n)
    out.mkdir(parents=True)
    shutil.copyfile(HERE/"protocol.json",out/"protocol.json")
    manifest={"source":{p.name:sha(p) for p in HERE.iterdir() if p.suffix in {".py",".cpp",".json"}},
              "cpu_affinity":sorted(os.sched_getaffinity(0)),"visible_cuda":os.environ.get("CUDA_VISIBLE_DEVICES"),
              "frozen_release":str(root)}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    subprocess.run(["g++","-O2","-std=c++17","-pthread","-I",str(root/"native"),str(HERE/"stock_prior.cpp"),"-o",str(out/"stock-prior")],check=True)
    from corpus import extract
    extract(args.train_games,args.future_games,out/"stock-prior",root,out,protocol["seed"])
    from train import fit
    fit(out,protocol["seed"])

if __name__=="__main__":
    main()
