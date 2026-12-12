"""Freeze the equal-inclusion 32-root policy in a standalone Linux submission ZIP."""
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
from benchmarks.private_danger.instrument import OUT as CENSUS, PARENT_SHA, replace_once
from benchmarks.submission_composition.study import read, sha
from benchmarks.compute_slot import compute_slot

OUT = ROOT / "dist/fogitos-king-balanced-roots-rc1.zip"
NAME = "Fogitos King Balanced Roots RC1"
DESIGN = ROOT / "benchmarks/plans/private-king-balanced-roots-rc1.json"
CENSUS_SHA = "4d8b42a2555b22a1556eeeddb33d674288eac9cf562583a920ae50421a45e93b"


def build():
    assert sha(CENSUS) == CENSUS_SHA and read(DESIGN)["parent"] == PARENT_SHA
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
        target = Path(tmp)/"candidate.zip"
        with zipfile.ZipFile(CENSUS) as src, zipfile.ZipFile(target,"w") as dest:
            engine = "correctness/source/src/fow_chess/engine_v2.py"
            adapter = "benchmarks/misty_deadline_contract/adapter.py"
            base = b"            fens = self.enumerator.sample_root_fens(n=i_sample_size, rng=self.rng)\n"
            updates = {
                engine: replace_once(src.read(engine),base,base+b"            from balanced_roots import choose\n            fens = choose(self, _bounded, fens, i_sample_size)\n"),
                adapter: replace_once(src.read(adapter),b"        append_histogram(row, turn, self.side)\n",
                     b"        append_histogram(row, turn, self.side)\n        row['kingRootBalance'] = getattr(turn, 'king_balance', None)\n"),
                "balanced_roots.py":Path(__file__).with_name("balanced_roots.py").read_bytes(),
                "launch.py":replace_once(src.read("launch.py"),b"Fogitos Private King Census RC1",NAME.encode())}
            manifest=json.loads(src.read("package-manifest.json"))
            manifest.update(candidate=NAME,diagnosticsOnly=False,instrumentedParentSha256=CENSUS_SHA)
            for name,data in updates.items():
                manifest["files"][name]=dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
            updates["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
            entries=sorted(src.infolist(),key=lambda entry:entry.header_offset)
            ends=[entry.header_offset for entry in entries[1:]]+[src.start_dir]
            for entry,end in zip(entries,ends,strict=True):
                if entry.filename not in updates:
                    item=copy.copy(entry)
                    item.header_offset=dest.fp.tell()
                    src.fp.seek(entry.header_offset)
                    dest.fp.write(src.fp.read(end-entry.header_offset))
                    dest.filelist.append(item)
                    dest.NameToInfo[item.filename]=item
            dest.start_dir=dest.fp.tell()
            for name,data in sorted(updates.items()):
                entry=zipfile.ZipInfo(name,(2026,11,14,0,0,0))
                entry.create_system=3
                entry.external_attr=0o100644 << 16
                dest.writestr(entry,data)
        with zipfile.ZipFile(target) as z:
            assert set(z.namelist()) == set(manifest["files"])|{"package-manifest.json"}
            assert len(z.namelist())==len(set(z.namelist())) and z.testzip() is None
            assert all(hashlib.sha256(z.read(n)).hexdigest()==v["sha256"] for n,v in manifest["files"].items())
        if OUT.exists():
            assert sha(target)==sha(OUT)
        else:
            os.link(target,OUT)
    return sha(OUT)


if __name__ == "__main__":
    with compute_slot("build private king balanced roots policy"):
        print(build())
