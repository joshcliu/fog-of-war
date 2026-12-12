"""Build the Fogitos Hidden Attack RC1 Linux research checkpoint."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.checkpoint_rollouts.build import PARENT, replace_once
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import sha

NAME = "Fogitos Hidden Attack RC1"
OUT = ROOT/"dist/fogitos-hidden-attack-rc1.zip"
PARENT_HASH = "55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"


def build():
    assert sha(PARENT) == PARENT_HASH
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp, zipfile.ZipFile(PARENT) as parent:
        output = Path(tmp)/OUT.name
        launch = replace_once(parent.read("launch.py"), "Fogitos v5 — combined correctness repair".encode(), NAME.encode())
        launch = replace_once(launch, b"    import arena_logging\n",
            b"    sys.path.append(str(ROOT/'vendor/mit-starter'))\n"
            b"    import hidden_attacks_controller\n    hidden_attacks_controller.install()\n    import arena_logging\n")
        detector = replace_once(Path(__file__).with_name("anytime_mix.py").read_bytes(),
            b"from benchmarks.position_leverage.hidden_defenses import offers",
            b"from hidden_attacks_policy import offers")
        edits = {
            "launch.py":launch,
            "hidden_attacks_controller.py":Path(__file__).with_name("ranked_controller.py").read_bytes(),
            "hidden_attacks_policy.py":Path(__file__).with_name("ranked_policy.py").read_bytes(),
            "hidden_attacks_detector.py":detector,
            "king_information_policy.py":(ROOT/"benchmarks/king_information/policy.py").read_bytes(),
        }
        manifest = json.loads(parent.read("package-manifest.json"))
        manifest.update(candidate=NAME, baseArchiveSha256=PARENT_HASH, experimental=True)
        for name, data in edits.items():
            manifest["files"][name] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        edits["package-manifest.json"] = (json.dumps(manifest,indent=2)+"\n").encode()
        # Preserve the exact Linux payload bytes regardless of the host zlib version.
        members = sorted(parent.infolist(), key=lambda item:item.header_offset)
        ends = [item.header_offset for item in members[1:]] + [parent.start_dir]
        with zipfile.ZipFile(output,"x") as result:
            for item, end in zip(members, ends, strict=True):
                if item.filename in edits:
                    continue
                parent.fp.seek(item.header_offset)
                clone = copy.copy(item)
                clone.header_offset = result.fp.tell()
                result.fp.write(parent.fp.read(end-item.header_offset))
                result.filelist.append(clone)
                result.NameToInfo[clone.filename] = clone
            result.start_dir = result.fp.tell()
            for name, data in sorted(edits.items()):
                item = zipfile.ZipInfo(name, (2026,11,14,0,0,0))
                item.create_system = 3
                item.external_attr = 0o100644 << 16
                result.writestr(item,data)
        with zipfile.ZipFile(output) as archive:
            assert archive.testzip() is None
            assert len(archive.namelist()) == len(set(archive.namelist())) == len(manifest["files"])+1
            assert output.stat().st_size < 128*1024**2
            for name,spec in manifest["files"].items():
                data=archive.read(name)
                assert spec==dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest()),name
        if OUT.is_file():
            assert sha(OUT)==sha(output)
        else:
            os.link(output,OUT)
    return sha(OUT)

if __name__=="__main__":
    with compute_slot("build and verify the Hidden Attack RC1 research package"):
        print(build())
