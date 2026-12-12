"""Give both 128-root players the same low-clock width before comparing their sampling."""
import argparse
from collections import Counter
from copy import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
if __name__=="__main__":
    os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
from benchmarks.compiled_reach import strata_matches as study
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_slip.native import replace
from benchmarks.submission_composition.study import read,save,sha,unpack

ARCHIVE="fogitos-clocked-strata-128-rc3.zip"
REFERENCE="fogitos-clocked-uniform-128-rc3.zip"


def compose(src,target,label,enabled):
    with ZipFile(src) as base, ZipFile(target,"x") as dst:
        manifest=study.index(base)
        anchor="    if turn is None or size <= n:"
        code="""    if turn is not None and size > 32 and turn.search_deadline - start < 1.0:
        turn.root_strata = dict(mode="clock32", scanned=0)
        return enum.sample_root_fens(n=min(32,n), rng=rng)
    if turn is not None and size > n and not STRATIFY:
        turn.root_strata = dict(mode="uniform", scanned=0)
        return baseline()
"""
        source=replace(base.read(study.MODULE).decode(),anchor,code+anchor)
        source=replace(source,"import chess\n","import chess\n\nSTRATIFY = "+str(enabled)+"\n")
        edits={study.MODULE:source.encode(),"launch.py":replace(base.read("launch.py").decode(),manifest["candidate"],label).encode()}
        manifest.update(candidate=label,clockedParent=sha(src),stratified=enabled)
        for name,data in edits.items():
            compile(data,name,"exec")
            manifest["files"][name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        edits["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        for entry in base.infolist():
            dst.writestr(copy(entry),edits[entry.filename] if entry.filename in edits else base.read(entry))


def prepare(design):
    src=ROOT/design["sourceArchive"]
    folder=ROOT/".build"/design["id"]
    with compute_slot(design["id"]+" lock both packages"):
        assert sha(src)==design["remoteHashes"][design["sourceArchive"]]
        folder.mkdir(exist_ok=False)
        for name,arm,enabled in [(ARCHIVE,"wide",True),(REFERENCE,"release",False)]:
            compose(src,folder/name,design["labels"][arm],enabled)
        with ZipFile(folder/ARCHIVE) as a, ZipFile(folder/REFERENCE) as b:
            x,y=study.index(a)["files"],study.index(b)["files"]
            assert x.keys()==y.keys() and {n for n in x if x[n]!=y[n]}=={study.MODULE,"launch.py"}
            assert a.read(study.MODULE).replace(b"STRATIFY = True",b"STRATIFY = False")==b.read(study.MODULE)
        ref=str((folder/REFERENCE).relative_to(ROOT))
        plan=dict(design,archives={"release":ref},remoteHashes={**design["remoteHashes"],ref:sha(folder/REFERENCE)},
                  lockedCandidate=sha(folder/ARCHIVE),lockedReference=sha(folder/REFERENCE))
        path=folder/"locked.json"
        save(path,plan)
    return plan,path


def build(plan,out):
    from subprocess import run
    folder=ROOT/".build"/plan["id"]
    for name in [REFERENCE,ARCHIVE]:
        shutil.copyfile(folder/name,out/name)
    assert sha(out/ARCHIVE)==plan["lockedCandidate"] and sha(out/REFERENCE)==plan["lockedReference"]
    unpack(out/ARCHIVE,out/"wide/package",plan["lockedCandidate"])
    wires={}
    for arm in ("release","wide"):
        package=out/arm/"package"
        proc=run([ROOT/plan["python"],"-B",Path(__file__).with_name("clocked_strata_check.py"),
                  package/"correctness/source/src",arm,ROOT/plan["fixture"]],text=True,capture_output=True)
        if proc.returncode:raise RuntimeError(proc.stderr[-1800:])
        wire=study.wire(ROOT/plan["python"],package,out/(arm+"-wire.jsonl"),plan["wireSeed"])
        wires[arm]=dict(checks=json.loads(proc.stdout),wire=wire)
    receipt=dict(archive=plan["lockedCandidate"],reference=plan["lockedReference"],arms=wires)
    save(out/"qualification.json",receipt)
    return receipt


def activation(rows,arm):
    counts=Counter(study.prev.activation(rows,"wide"))
    for row in rows:
        entry=row["rootStrata"]
        if entry is None:continue
        mode=entry["mode"]
        assert mode in (("all","clock32","reserve","stratified") if arm=="wide" else ("all","clock32","uniform"))
        if mode=="clock32":assert len(row["roots"])<=32
        if mode=="stratified":assert 128<entry["scanned"]==min(1024,row["currentWorlds"])
        counts[mode]+=1
    return dict(counts)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    if args.game is None:
        plan,path=prepare(plan)
        study.matches.run(plan,path.resolve(),"wide",ARCHIVE,build,lambda rows:study.summary(plan,rows))
    else:
        with patch.object(study.live,"strict_audit",study.audit),patch.object(study.roster,"closed_audit",study.live.audited_result),patch.object(study.prior,"activation",activation):
            study.prior.game(plan,args.game)
