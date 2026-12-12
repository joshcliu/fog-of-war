"""Reduce the sampler cost and reserve a second for search before attempting extra work."""
import argparse
from copy import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
if __name__=="__main__":
    os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
from benchmarks.compiled_reach import strata_matches as study
from benchmarks.opponent_slip.native import replace
from benchmarks.submission_composition.study import read,save,sha,unpack

HERE=Path(__file__).resolve().parent
ARCHIVE="fogitos-stratified-roots-128-rc2.zip"


def install_policy(source):
    source=replace(source,"turn.search_deadline - .150","turn.search_deadline - 1.0")
    start=source.index("    keys = []")
    end=source.index("    indices = representatives",start)
    return source[:start]+'''    from .strata_native import batch
    if now() >= stop:
        turn.root_strata = dict(mode="reserve", scanned=0, seconds=now()-start)
        return pool[:count]
    keys = batch(pool, side)
    if now() >= stop:
        turn.root_strata = dict(mode="reserve", scanned=len(pool), seconds=now()-start)
        return pool[:count]
'''+source[end:]


def build(plan,out):
    src=ROOT/plan["previousArchive"]
    archive=out/ARCHIVE
    lib=out/"king_masks.so"
    subprocess.run(["cc","-O3","-std=c11","-shared","-fPIC","-Wall","-Werror",HERE/"king_masks.c","-o",lib],check=True)
    with ZipFile(src) as base, ZipFile(archive,"x") as dst:
        m=study.index(base)
        folder=study.MODULE.rsplit("/",1)[0]+"/"
        edits={study.MODULE:install_policy(base.read(study.MODULE).decode()).encode(),
               folder+"king_masks.so":lib.read_bytes(),folder+"strata_native.py":(HERE/"strata_native.py").read_bytes(),
               "sources/king_masks.c":(HERE/"king_masks.c").read_bytes(),
               "launch.py":replace(base.read("launch.py").decode(),m["candidate"],plan["labels"]["wide"]).encode()}
        m.update(candidate=plan["labels"]["wide"],previousVariant=sha(src))
        for n,data in edits.items():
            m["files"][n]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        edits["package-manifest.json"]=(json.dumps(m,indent=2)+"\n").encode()
        for entry in base.infolist():
            dst.writestr(copy(entry),edits.pop(entry.filename) if entry.filename in edits else base.read(entry))
        for n,data in edits.items():
            info=copy(base.getinfo(study.MODULE))
            info.filename=n
            dst.writestr(info,data)
    package=out/"wide/package"
    digest=sha(archive)
    unpack(archive,package,digest)
    proc=subprocess.run([ROOT/plan["python"],"-B",HERE/"strata_native_check.py",package/"correctness/source/src",
                         ROOT/plan["fixture"]],capture_output=True,text=True)
    if proc.returncode:raise RuntimeError(proc.stderr[-1600:])
    tested=json.loads(proc.stdout)
    opened=study.wire(ROOT/plan["python"],package,out/"wire.jsonl",plan["wireSeed"])
    row,=study.prior.metrics(out/"wire.jsonl")
    assert row["rootStrata"]["mode"]=="all"
    receipt=dict(archive=digest,reference=sha(ROOT/plan["archives"]["release"]),kernel=sha(lib),
                 qualification=tested,wire=opened)
    save(out/"qualification.json",receipt)
    return receipt


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    if args.game is None:
        study.matches.run(plan,args.plan.resolve(),"wide",ARCHIVE,build,lambda rows:study.summary(plan,rows))
    else:
        with patch.object(study.live,"strict_audit",study.audit),patch.object(study.roster,"closed_audit",study.live.audited_result),patch.object(study.prior,"activation",study.activation):
            study.prior.game(plan,args.game)
