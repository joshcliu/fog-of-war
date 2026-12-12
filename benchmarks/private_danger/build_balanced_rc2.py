"""Repair RC1's stale engine integrity pin after verifying that the protected method is identical."""
import ast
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
from benchmarks.private_danger.build_balanced import OUT as RC1, CENSUS, NAME as RC1_NAME, build as build_rc1
from benchmarks.submission_composition.study import sha
from benchmarks.checkpoint_rollouts.build import replace_once
from benchmarks.compute_slot import compute_slot

NAME="Fogitos King Balanced Roots RC2"
OUT=ROOT/"dist/fogitos-king-balanced-roots-rc2.zip"
RC1_SHA="54718f6cf17f3370ed39c661d7f4651dad215c2918c0d1e4938629f3b0c8e647"


def protected(source):
    text=source.decode()
    members=next(node for node in ast.parse(text).body if isinstance(node,ast.ClassDef) and node.name=="EngineV2").body
    method=next(node for node in members if isinstance(node,ast.FunctionDef) and node.name=="_catastrophe_prune")
    start=min([method.lineno]+[d.lineno for d in method.decorator_list])
    return "\n".join(text.splitlines()[start-1:method.end_lineno])


def build():
    assert sha(RC1)==RC1_SHA
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp, zipfile.ZipFile(CENSUS) as old:
        target=Path(tmp)/"corrected.zip"
        with zipfile.ZipFile(RC1) as src, zipfile.ZipFile(target,"w") as dst:
            engine="correctness/source/src/fow_chess/engine_v2.py"
            patch="benchmarks/misty_catastrophe_shortcircuit/patch.py"
            baseline, changed=old.read(engine),src.read(engine)
            original_pin=hashlib.sha256(baseline).hexdigest().encode()
            verified_pin=hashlib.sha256(changed).hexdigest().encode()
            assert protected(baseline)==protected(changed) and original_pin!=verified_pin
            assert src.read(patch)==old.read(patch)
            updates={patch:replace_once(src.read(patch),original_pin,verified_pin),
                     "launch.py":replace_once(src.read("launch.py"),RC1_NAME.encode(),NAME.encode())}
            manifest=json.loads(src.read("package-manifest.json"))
            manifest.update(candidate=NAME,repairedArchiveSha256=RC1_SHA)
            for n,data in updates.items():
                manifest["files"][n]=dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
            updates["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
            entries=sorted(src.infolist(),key=lambda x:x.header_offset)
            ends=[x.header_offset for x in entries[1:]]+[src.start_dir]
            for item,end in zip(entries,ends,strict=True):
                if item.filename not in updates:
                    info=copy.copy(item)
                    info.header_offset=dst.fp.tell()
                    src.fp.seek(item.header_offset)
                    dst.fp.write(src.fp.read(end-item.header_offset))
                    dst.filelist.append(info)
                    dst.NameToInfo[info.filename]=info
            dst.start_dir=dst.fp.tell()
            for n,data in sorted(updates.items()):
                info=zipfile.ZipInfo(n,(2026,11,14,0,0,0))
                info.create_system=3
                info.external_attr=0o100644 << 16
                dst.writestr(info,data)
        with zipfile.ZipFile(target) as z:
            assert len(z.namelist())==len(manifest["files"])+1 and z.testzip() is None
            assert all(hashlib.sha256(z.read(n)).hexdigest()==v["sha256"] for n,v in manifest["files"].items())
        if OUT.exists():assert sha(OUT)==sha(target)
        else:os.link(target,OUT)
    return sha(OUT)


if __name__=="__main__":
    with compute_slot("rebuild and verify the actual engine pin"):
        print(build())
