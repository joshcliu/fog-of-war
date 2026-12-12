"""Build the two-turn king escape candidate from the pristine Linux release."""
import hashlib
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.checkpoint_rollouts import build as rc1
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot

CONFIG=ROOT/"benchmarks/plans/king-escape-verified-rc2.json"
OUTPUT=ROOT/"dist/fogitos-king-escape-verified-rc2.zip"
HOOK=Path(__file__).with_name("escape_policy.py")
NAME="Fogitos Verified Escape RC2"


def build(path):
    import copy
    import json
    import os
    import tempfile
    import zipfile
    expected=read(CONFIG)["parentSha256"]
    assert sha(rc1.PARENT)==expected
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        target=Path(tmp)/"king-escape.zip"
        with zipfile.ZipFile(rc1.PARENT) as source, zipfile.ZipFile(target,"w") as out:
            launch=rc1.replace_once(source.read("launch.py"), "Fogitos v5 — combined correctness repair".encode(), NAME.encode())
            launch=rc1.replace_once(launch,b"    import arena_logging\n",
                b"    sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))\n    import verified_escape_policy\n    verified_escape_policy.install(seed)\n    import arena_logging\n")
            updates={"escape_policy.py":HOOK.read_bytes(), "verified_escape_policy.py":HOOK.with_name("verified_escape_policy.py").read_bytes(),"launch.py":launch}
            manifest=json.loads(source.read("package-manifest.json"))
            manifest.update(candidate=NAME,baseArchiveSha256=expected,experimental=True)
            for n,v in updates.items():
                manifest["files"][n]=dict(sha256=hashlib.sha256(v).hexdigest(),bytes=len(v))
            updates["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
            infos=sorted(source.infolist(),key=lambda i:i.header_offset)
            ends=[i.header_offset for i in infos[1:]]+[source.start_dir]
            for entry,end in zip(infos,ends):
                if entry.filename in updates:continue
                source.fp.seek(entry.header_offset)
                info=copy.copy(entry); info.header_offset=out.fp.tell()
                out.fp.write(source.fp.read(end-entry.header_offset))
                out.filelist.append(info);out.NameToInfo[info.filename]=info
            out.start_dir=out.fp.tell()
            for n,v in sorted(updates.items()):
                entry=zipfile.ZipInfo(n,(2026,11,14,0,0,0))
                entry.create_system=3;entry.external_attr=0o100644 << 16
                out.writestr(entry,v)
        with zipfile.ZipFile(target) as archive:
            assert archive.testzip() is None and len(archive.namelist())==len(set(archive.namelist()))==len(manifest["files"])+1
            assert target.stat().st_size<128*1024**2
            for n,v in manifest["files"].items():assert hashlib.sha256(archive.read(n)).hexdigest()==v["sha256"]
        if path.exists():assert sha(path)==sha(target)
        else:os.link(target,path)
    print(json.dumps(dict(archive=str(path),sha256=sha(path),bytes=path.stat().st_size)),flush=True)


if __name__=="__main__":
    with compute_slot("build frozen-release independently verified king escape checkpoint"):
        build(OUTPUT)
