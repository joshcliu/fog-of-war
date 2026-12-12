"""Build a portable byte-identical overlay on the frozen, already-compiled Linux ZIP."""
import argparse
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
from benchmarks.submission_composition.study import read, sha
from benchmarks.compute_slot import compute_slot

CONFIG = ROOT / "benchmarks/plans/paired-rollout-checkpoint-rc1.json"
PARENT = ROOT / "results/sketch5-fogitos-v5-release-2026-11-07-v1/fogitos-v5.zip"
MODEL = ROOT / "results/sketch5-public-prior-foundation-2026-11-12-v2/current-95110001.json"
CONTROLLER = ROOT / "benchmarks/checkpoint_rollouts/controller.py"
DEPENDENCIES = ("benchmarks/public_policy/learning_data.py", "benchmarks/public_prior/inference.py",
                "benchmarks/opponent_portfolio/rollout_opponent.py")
OUTPUT = ROOT / "dist/fogitos-paired-rollouts-rc1.zip"


def replace_once(data, old, new):
    assert data.count(old) == 1, old
    return data.replace(old, new)


def build(path):
    cfg = read(CONFIG)
    assert sha(PARENT) == cfg["parentSha256"] and sha(MODEL) == cfg["modelSha256"]
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        target = Path(tmp)/"candidate.zip"
        with zipfile.ZipFile(PARENT) as parent, zipfile.ZipFile(target, "w") as output:
            changes = {name: (ROOT/name).read_bytes() for name in DEPENDENCIES}
            changes.update({"rollout_choice.py": CONTROLLER.read_bytes(), "rollout-model.json": MODEL.read_bytes(),
                            "rollout-config.json": CONFIG.read_bytes()})
            launch = parent.read("launch.py")
            changes["launch.py"] = replace_once(launch, b"    import arena_logging\n",
                b"    os.environ['OPENBLAS_NUM_THREADS'] = os.environ['OMP_NUM_THREADS'] = '1'\n"
                b"    import rollout_choice\n    rollout_choice.install(ROOT, seed)\n    import arena_logging\n")
            changes["launch.py"] = replace_once(changes["launch.py"], "Fogitos v5 — combined correctness repair".encode(),
                                                b"Fogitos Paired Rollouts RC1")
            adapter = "benchmarks/misty_deadline_contract/adapter.py"
            changes[adapter] = replace_once(parent.read(adapter), b"reserve=min(.15,.10*allowance)",
                b"reserve=min(.15,.10*allowance) + getattr(self, 'rollout_reserve_seconds', 0.)")
            manifest = json.loads(parent.read("package-manifest.json"))
            manifest.update(candidate="Fogitos Paired Rollouts RC1", baseArchiveSha256=cfg["parentSha256"],
                            experimental=True, policyModelSha256=cfg["modelSha256"])
            for name, data in changes.items():
                manifest["files"][name] = dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
            changes["package-manifest.json"] = (json.dumps(manifest, indent=2)+"\n").encode()
            # Preserve existing compressed bytes. Recompression varies across zlib versions.
            infos = sorted(parent.infolist(), key=lambda i: i.header_offset)
            ends = [info.header_offset for info in infos[1:]] + [parent.start_dir]
            for original, end in zip(infos, ends):
                if original.filename in changes:
                    continue
                parent.fp.seek(original.header_offset)
                raw = parent.fp.read(end-original.header_offset)
                info = copy.copy(original)
                info.header_offset = output.fp.tell()
                output.fp.write(raw)
                output.filelist.append(info)
                output.NameToInfo[info.filename] = info
            output.start_dir = output.fp.tell()
            for name, data in sorted(changes.items()):
                entry = zipfile.ZipInfo(name, (2026, 11, 14, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                output.writestr(entry, data)
        with zipfile.ZipFile(target) as result:
            assert result.testzip() is None
            assert len(result.namelist()) == len(set(result.namelist())) == len(manifest["files"]) + 1
            assert target.stat().st_size < 128*1024**2
            for name, expected in manifest["files"].items():
                assert hashlib.sha256(result.read(name)).hexdigest() == expected["sha256"], name
        if path.exists():
            assert sha(path) == sha(target), "existing checkpoint differs"
        else:
            os.link(target, path)
    print(json.dumps(dict(archive=str(path), sha256=sha(path), bytes=path.stat().st_size)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    with compute_slot("build and verify paired-rollouts-rc1"):
        build(args.output)

