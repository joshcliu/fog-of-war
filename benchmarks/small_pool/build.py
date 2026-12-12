"""Create the standalone small-pool Linux checkpoint without modifying release files."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.checkpoint_rollouts.build import PARENT, replace_once
from benchmarks.submission_composition.study import sha, read
from benchmarks.compute_slot import compute_slot

NAME = "Fogitos Complete Small Pool RC1"
OUT = ROOT/"dist/fogitos-complete-small-pool-rc1.zip"
DESIGN = ROOT/"benchmarks/plans/complete-small-pool-rc1.json"


def build():
    parent_hash = read(DESIGN)["parentSha256"]
    assert sha(PARENT) == parent_hash
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp, zipfile.ZipFile(PARENT) as parent:
        target = Path(tmp)/OUT.name
        launch = replace_once(parent.read("launch.py"), "Fogitos v5 — combined correctness repair".encode(), NAME.encode())
        launch = replace_once(launch, b"    import arena_logging\n", b"    import small_pool\n    small_pool.install()\n    import arena_logging\n")
        changes = {"launch.py":launch, "small_pool.py":Path(__file__).with_name("policy.py").read_bytes()}
        manifest = json.loads(parent.read("package-manifest.json"))
        manifest.update(candidate=NAME,baseArchiveSha256=parent_hash,experimental=True)
        for name, data in changes.items():
            manifest["files"][name] = dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
        changes["package-manifest.json"] = (json.dumps(manifest, indent=2)+"\n").encode()
        # Preserve frozen Linux payloads and reproduce the ZIP across host zlib versions.
        entries = sorted(parent.infolist(),key=lambda e:e.header_offset)
        ends = [e.header_offset for e in entries[1:]] + [parent.start_dir]
        with zipfile.ZipFile(target,"w") as out:
            for entry,end in zip(entries,ends,strict=True):
                if entry.filename in changes:
                    continue
                parent.fp.seek(entry.header_offset)
                item = copy.copy(entry)
                item.header_offset = out.fp.tell()
                out.fp.write(parent.fp.read(end-entry.header_offset))
                out.filelist.append(item)
                out.NameToInfo[item.filename] = item
            out.start_dir = out.fp.tell()
            for name,data in sorted(changes.items()):
                entry = zipfile.ZipInfo(name,(2026,11,14,0,0,0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                out.writestr(entry,data)
        with zipfile.ZipFile(target) as check:
            assert check.testzip() is None
            assert len(check.namelist())==len(set(check.namelist()))==len(manifest["files"])+1
            assert target.stat().st_size < 128*1024**2
            assert sum(i.file_size for i in check.infolist()) < 512*1024**2
            for name,spec in manifest["files"].items():
                assert hashlib.sha256(check.read(name)).hexdigest()==spec["sha256"]
        if OUT.exists():
            assert sha(OUT)==sha(target)
        else:
            os.link(target,OUT)
    return sha(OUT)


if __name__=="__main__":
    with compute_slot("build complete small pool standalone ZIP"):
        print(build())
