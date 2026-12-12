"""Rebind the existing integrity pin after verifying the sole engine-source edit."""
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

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
if __name__=="__main__":
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")
from benchmarks.compiled_reach import strata_matches as study
from benchmarks.opponent_slip.native import replace
from benchmarks.submission_composition.study import read, save, sha, unpack

PATCH = "benchmarks/misty_catastrophe_shortcircuit/patch.py"


def build(plan,out):
    failed=ROOT/plan["failedArchive"]
    original=ROOT/plan["archives"]["release"]
    archive=out/study.ARCHIVE
    with ZipFile(original) as base, ZipFile(failed) as source, ZipFile(archive,"x") as target:
        original_engine=base.read(study.ENGINE).decode()
        edited=source.read(study.ENGINE).decode()
        expected=replace(original_engine, "            fens = self.enumerator.sample_root_fens(n=i_sample_size, rng=self.rng)",
            "            from .root_strata import sample\n"
            "            fens = sample(self.enumerator, i_sample_size, self.rng, self.perspective, _bounded.CURRENT)")
        assert expected==edited and base.read(PATCH)==source.read(PATCH)
        digest=lambda b:hashlib.sha256(b).hexdigest()
        manifest=study.index(source)
        repaired=replace(source.read(PATCH).decode(),digest(original_engine.encode()),digest(edited.encode())).encode()
        assert manifest["baseArchiveSha256"]==sha(original)
        manifest["files"][PATCH]=dict(bytes=len(repaired),sha256=digest(repaired))
        manifest["integrityPinRepairParent"]=sha(failed)
        edits={PATCH:repaired,"package-manifest.json":(json.dumps(manifest,indent=2)+"\n").encode()}
        for entry in source.infolist():
            target.writestr(copy(entry),edits[entry.filename] if entry.filename in edits else source.read(entry))
    package=out/"wide/package"
    checksum=sha(archive)
    unpack(archive,package,checksum)
    tested=subprocess.run([ROOT/plan["python"],"-B",Path(__file__).with_name("strata_qualification.py"),
                           package/"correctness/source/src"],capture_output=True,text=True,check=True)
    try:
        wire=study.wire(ROOT/plan["python"],package,out/"wire.jsonl",plan["wireSeed"])
    except Exception as exc:
        save(out/"wire-error.json",dict(error=str(exc),stderr=getattr(exc,"private_diagnostics",None)))
        raise
    row,=study.prior.metrics(out/"wire.jsonl")
    assert row["rootStrata"]["mode"]=="all" and row["wideRefinement"]["requested"]==128
    receipt=dict(archive=checksum,parent=sha(original),guardFunctionUnchanged=True,
                 sampler=json.loads(tested.stdout),wire=wire)
    save(out/"qualification.json",receipt)
    return receipt


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    if args.game is None:
        study.matches.run(plan,args.plan.resolve(),"wide",study.ARCHIVE,build,lambda rows:study.summary(plan,rows))
    else:
        with patch.object(study.live,"strict_audit",study.audit), patch.object(study.roster,"closed_audit",study.live.audited_result), patch.object(study.prior,"activation",study.activation):
            study.prior.game(plan,args.game)
