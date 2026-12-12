"""Build the Linux research checkpoint using the frozen compiled solver and fitted reply model."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_small_pool.package import SOLVER, SOLVER_HASH
from benchmarks.checkpoint_rollouts.build import replace_once
from benchmarks.submission_composition.study import sha
from benchmarks.compute_slot import compute_slot

NAME="Fogitos Reply Reach RC1"
MODEL=ROOT/"results/local-reply-propensity-2026-11-14-v1/model.json"
OUT=ROOT/"dist/fogitos-reply-reach-rc1.zip"
SOURCE="correctness/source/src/fow_chess/cfr/gt_cfr.py"


def package():
    parent=ROOT/SOLVER
    assert sha(parent)==SOLVER_HASH
    with tempfile.TemporaryDirectory(dir=OUT.parent) as temp, zipfile.ZipFile(parent) as src:
        target=Path(temp)/"candidate.zip"
        manifest=json.loads(src.read("package-manifest.json"))
        launch=replace_once(src.read("launch.py"),b"Fogitos Compiled Reach RC2",NAME.encode())
        launch=replace_once(launch,b"    import arena_logging\n",
              b"    sys.path.append(str(ROOT/'vendor/mit-starter'))\n    import reply_solver\n    reply_solver.install()\n    import arena_logging\n")
        insertion=b"        _gadget = ResolveGadget(_gifts, margin=gadget_margin, alpha=_alpha_iter)"
        solver=replace_once(src.read(SOURCE),insertion,b"        from reply_solver import alpha_for\n        _alpha_iter = alpha_for(root_boards, _alpha_iter)\n"+insertion)
        files={"launch.py":launch,SOURCE:solver,"reply-model.json":MODEL.read_bytes()}
        for name,source in [("reply_solver.py","solver_policy.py"),("reply_features.py","propensity.py"),("reply_posterior.py","policy.py")]:
            files[name]=Path(__file__).with_name(source).read_bytes()
        for name,data in files.items():
            manifest["files"][name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=NAME,experimental=True,baseArchiveSha256=SOLVER_HASH,replyModelSha256=sha(MODEL))
        files["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        entries=sorted(src.infolist(),key=lambda i:i.header_offset)
        with zipfile.ZipFile(target,"x") as dst:
            for entry,end in zip(entries,[i.header_offset for i in entries[1:]]+[src.start_dir],strict=True):
                if entry.filename in files:
                    continue
                src.fp.seek(entry.header_offset)
                clone=copy.copy(entry)
                clone.header_offset=dst.fp.tell()
                dst.fp.write(src.fp.read(end-entry.header_offset))
                dst.filelist.append(clone)
                dst.NameToInfo[clone.filename]=clone
            dst.start_dir=dst.fp.tell()
            for name,data in sorted(files.items()):
                info=zipfile.ZipInfo(name,(2026,11,14,0,0,0))
                info.create_system=3
                info.external_attr=0o100644<<16
                dst.writestr(info,data)
        with zipfile.ZipFile(target) as check:
            assert len(check.namelist())==len(set(check.namelist()))==len(manifest["files"])+1 and check.testzip() is None
            for name,desc in manifest["files"].items():
                data=check.read(name)
                assert len(data)==desc["bytes"] and hashlib.sha256(data).hexdigest()==desc["sha256"]
        if OUT.is_file():
            assert sha(OUT)==sha(target)
        else:
            os.link(target,OUT)
    return sha(OUT)


if __name__=="__main__":
    with compute_slot("build and check the complete Reply Reach archive"):
        print(package())
