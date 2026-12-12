"""Rebuild the research package from frozen weights and test its Linux launch and private solver."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.strategic_options.check_residual_archive import PROBE
from benchmarks.strategic_options.package_residual_player import build
from benchmarks.submission_composition.study import read,save,sha,unpack


def run(p):
    with compute_slot(p["id"]):
        out=ROOT/p["output"];out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        try:
            for name,h in {**p["hashes"],**p["remoteHashes"]}.items():
                assert sha(ROOT/name)==h,name
            import numpy as np
            import torch
            torch.set_num_threads(1)
            weights=torch.load(ROOT/p["model"],map_location="cpu",weights_only=True)
            portable=out/"opponent-replies.npz"
            with portable.open("xb") as f:
                np.savez_compressed(f,**{k:v.numpy() for k,v in weights.items() if k!="squares" and not k.startswith("value.")})
            build(out,portable,p["parameterHashes"])
            archive=out/"fogitos-32-plus-96-private-search-rc1.zip"
            pkg=out/"package"
            unpack(archive,pkg,sha(archive))
            ref=read(ROOT/p["macBuild"])
            with ZipFile(archive) as z:
                manifest=sha256(z.read("package-manifest.json")).hexdigest()
                contents=json.loads(z.read("package-manifest.json"))
            contents["files"].pop("opponent-replies.npz")
            payload=sha256(json.dumps(contents,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            assert manifest==p["expectedLinuxManifest"]
            assert payload==p["otherPayloadHash"] and sha(pkg/"wide-policy.so")==ref["library"]
            native=ROOT/p["nativePython"]
            env=dict(os.environ,OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
            cmd=[native,"-I","-S","-B","-c",PROBE,pkg,ROOT/p["fixtures"],ROOT/p["fixtureReference"],
                 pkg/"wide-policy.so",pkg/"runtime/site-packages"]
            r=subprocess.run(cmd,cwd=out,text=True,capture_output=True,timeout=180,env=env)
            (out/"private-probe.stderr").write_text(r.stderr)
            r.check_returncode()
            result=json.loads(r.stdout)
            wires={}
            for label,folder,disabled in (("frozen",ROOT/p["reference"],"1"),("off",pkg,"1"),("on",pkg,"0")):
                trace=out/(label+"-wire.jsonl")
                with patch.dict(os.environ,{**env,"FOGITOS_RESIDUAL_OFF":disabled}):
                    wire(native,folder,trace,p["wireSeed"])
                row,=map(json.loads,trace.read_text().splitlines())
                assert ("residualSearch" in row)==(label=="on")
                wires[label]={k:row[k] for k in ("move","source","roots","digest")}
            assert wires["frozen"]==wires["off"]==wires["on"]
            save(out/"review.json",dict(archive=sha(archive),manifest=manifest,otherPayloadHash=payload,
                 identicalParameterMembers=len(p["parameterHashes"]),identicalArchive=sha(archive)==ref["archive"],
                 wire=wires["on"],defaultOffParity=True,privateProbe=result,strengthVerified=False))
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)))
            raise


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--plan",type=Path,required=True)
    run(read(ap.parse_args().plan))
