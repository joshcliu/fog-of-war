"""Compose the already-verified Linux solver and the already-verified small-pool search policy."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parents[2]
from benchmarks.checkpoint_rollouts.build import replace_once
from benchmarks.submission_composition.study import sha

NAME="Fogitos Compiled Small Pool RC1"
SOLVER="results/sketch5-compiled-reach-build-2026-11-14-rc2/fogitos-compiled-reach-rc2.zip"
SOLVER_HASH="08b311424541e7e8d50c5aee02fb4be6ce73e705e95a6ba376cf5b373c0c4015"
SMALL="dist/fogitos-complete-small-pool-rc1.zip"
SMALL_HASH="46500c044fc1e1b103e2156a1312bfe3aec8863a4237aa338e1852395ac2ba9f"
OUT=ROOT/"dist/fogitos-compiled-small-pool-rc1.zip"


def package():
    assert sha(ROOT/SOLVER)==SOLVER_HASH and sha(ROOT/SMALL)==SMALL_HASH
    with tempfile.TemporaryDirectory(dir=OUT.parent) as td, zipfile.ZipFile(ROOT/SOLVER) as parent, zipfile.ZipFile(ROOT/SMALL) as small:
        target=Path(td)/"candidate.zip"
        launch=replace_once(parent.read("launch.py"),b"Fogitos Compiled Reach RC2",NAME.encode())
        launch=replace_once(launch,b"    import arena_logging\n",b"    import small_pool\n    small_pool.install()\n    import arena_logging\n")
        assert launch==replace_once(small.read("launch.py"),b"Fogitos Complete Small Pool RC1",NAME.encode())
        policy=small.read("small_pool.py")
        assert policy==(ROOT/"benchmarks/small_pool/policy.py").read_bytes()
        manifest=json.loads(parent.read("package-manifest.json"))
        manifest.update(candidate=NAME,baseArchiveSha256=SOLVER_HASH,widthPolicySourceArchiveSha256=SMALL_HASH,experimental=True)
        edits={"launch.py":launch,"small_pool.py":policy}
        for name,data in edits.items():
            manifest["files"][name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        edits["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        entries=sorted(parent.infolist(),key=lambda i:i.header_offset)
        ends=[i.header_offset for i in entries[1:]]+[parent.start_dir]
        with zipfile.ZipFile(target,"x") as out:
            for entry,end in zip(entries,ends,strict=True):
                if entry.filename in edits:
                    continue
                parent.fp.seek(entry.header_offset)
                clone=copy.copy(entry)
                clone.header_offset=out.fp.tell()
                out.fp.write(parent.fp.read(end-entry.header_offset))
                out.filelist.append(clone)
                out.NameToInfo[clone.filename]=clone
            out.start_dir=out.fp.tell()
            for name,data in sorted(edits.items()):
                info=zipfile.ZipInfo(name,(2026,11,14,0,0,0))
                info.create_system=3
                info.external_attr=0o100644 << 16
                out.writestr(info,data)
        with zipfile.ZipFile(target) as check:
            assert len(check.namelist())==len(set(check.namelist()))==len(manifest["files"])+1 and check.testzip() is None
            assert target.stat().st_size<128*1024**2 and sum(i.file_size for i in check.infolist())<512*1024**2
            for name,spec in manifest["files"].items():
                data=check.read(name)
                assert spec==dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        if OUT.exists():
            assert sha(OUT)==sha(target)
        else:
            os.link(target,OUT)
    return sha(OUT)
