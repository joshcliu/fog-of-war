"""Package a standalone Linux candidate and verify its entire content manifest."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile
from benchmarks.checkpoint_rollouts.build import replace_once
from benchmarks.submission_composition.study import sha


def build(plan, out):
    parent = Path(plan["archive"])
    assert sha(parent) == plan["archiveSha256"]
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        tmp = Path(temp) / "candidate.zip"
        with zipfile.ZipFile(parent) as src, zipfile.ZipFile(tmp, "x") as dst:
            launch = replace_once(src.read("launch.py"), b"Fogitos Compiled Reach RC2", b"Fogitos Second Opinion RC1")
            launch = replace_once(launch, b"    import arena_logging\n", b"    import opinion_policy\n    opinion_policy.install()\n    import arena_logging\n")
            manifest = json.loads(src.read("package-manifest.json"))
            changes = {"launch.py":launch, "opinion_policy.py":Path(__file__).with_name("controller.py").read_bytes(),
                       "opinion_selection.py":Path(__file__).with_name("selection.py").read_bytes()}
            for name, data in changes.items():
                manifest["files"][name] = dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
            manifest.update(candidate="Fogitos Second Opinion RC1",baseArchiveSha256=sha(parent),experimental=True)
            changes["package-manifest.json"] = (json.dumps(manifest,indent=2)+"\n").encode()
            for info in src.infolist():
                dst.writestr(info,changes.pop(info.filename) if info.filename in changes else src.read(info.filename))
            for name, data in sorted(changes.items()):
                entry = zipfile.ZipInfo(name,(2026,11,14,0,0,0))
                entry.create_system=3
                entry.external_attr=0o100644 << 16
                dst.writestr(entry,data)
        with zipfile.ZipFile(tmp) as check:
            assert len(check.namelist()) == len(set(check.namelist())) == len(manifest["files"])+1
            assert check.testzip() is None
            assert tmp.stat().st_size < 128*1024**2 and sum(i.file_size for i in check.infolist()) < 512*1024**2
            for name,spec in manifest["files"].items():
                data = check.read(name)
                assert len(data) == spec["bytes"] and hashlib.sha256(data).hexdigest() == spec["sha256"]
        os.link(tmp,out)
    return sha(out)
