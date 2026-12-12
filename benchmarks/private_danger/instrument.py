"""Produce a deterministic research ZIP that logs sampled king locations after move selection."""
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
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import sha
from benchmarks.checkpoint_rollouts.build import PARENT, replace_once

OUT=ROOT/"dist/fogitos-private-king-census-rc1.zip"
PARENT_SHA="55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"


def build():
    assert sha(PARENT)==PARENT_SHA
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
        target=Path(tmp)/"census.zip"
        with zipfile.ZipFile(PARENT) as source,zipfile.ZipFile(target,"w") as dest:
            runtime="correctness/source/src/fow_bounded.py"
            adapter="benchmarks/misty_deadline_contract/adapter.py"
            changes={runtime:replace_once(source.read(runtime), b"    counts=fow_rust.king_risk_counts(fens,",
                   b"    turn.private_census_roots=fens\n    counts=fow_rust.king_risk_counts(fens,"),
                     adapter:replace_once(source.read(adapter),b"        self.own=chosen\n        return chosen,row",
                   b"        self.own=chosen\n        from private_king_census import append_histogram\n"
                   b"        append_histogram(row, turn, self.side)\n        return chosen,row"),
                     "private_king_census.py":Path(__file__).with_name("histogram.py").read_bytes(),
                     "launch.py":replace_once(source.read("launch.py"),"Fogitos v5 — combined correctness repair".encode(),
                                              b"Fogitos Private King Census RC1")}
            manifest=json.loads(source.read("package-manifest.json"))
            manifest.update(candidate="Fogitos Private King Census RC1",baseArchiveSha256=PARENT_SHA,
                            experimental=True,diagnosticsOnly=True)
            for n,v in changes.items():
                manifest["files"][n]=dict(sha256=hashlib.sha256(v).hexdigest(),bytes=len(v))
            changes["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
            infos=sorted(source.infolist(),key=lambda i:i.header_offset)
            ends=[i.header_offset for i in infos[1:]]+[source.start_dir]
            for entry,end in zip(infos,ends,strict=True):
                if entry.filename in changes:
                    continue
                source.fp.seek(entry.header_offset)
                info=copy.copy(entry)
                info.header_offset=dest.fp.tell()
                dest.fp.write(source.fp.read(end-entry.header_offset))
                dest.filelist.append(info)
                dest.NameToInfo[info.filename]=info
            dest.start_dir=dest.fp.tell()
            for n,v in sorted(changes.items()):
                info=zipfile.ZipInfo(n,(2026,11,14,0,0,0))
                info.create_system=3
                info.external_attr=0o100644 << 16
                dest.writestr(info,v)
        with zipfile.ZipFile(target) as z:
            assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(manifest["files"])+1
            assert all(hashlib.sha256(z.read(n)).hexdigest()==v["sha256"] for n,v in manifest["files"].items())
        if OUT.exists():
            assert sha(OUT)==sha(target)
        else:
            os.link(target,OUT)
    print(sha(OUT),flush=True)


if __name__=="__main__":
    with compute_slot("build private king census instrument"):
        build()
