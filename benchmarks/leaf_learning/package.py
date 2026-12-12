"""Assemble the unchanged native release and a standalone learned-leaf challenger."""
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read, save, sha, unpack

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
NAME = "Fogitos Learned Search Value RC1"
PREFIX = "correctness/source/src/fow_chess/cfr/"


def package(original, target, library, weights):
    with zipfile.ZipFile(original) as src, zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as dest:
        manifest = json.loads(src.read("package-manifest.json"))
        code = PREFIX + "leaf_eval_stockfish.py"
        edits = {
            code: replace(src.read(code).decode(), "        self._children_cache[cache_key] = out",
                          "        from .learned_world import adjust\n        out = adjust(board, perspective, out)\n"
                          "        self._children_cache[cache_key] = out").encode(),
            "launch.py": replace(src.read("launch.py").decode(), "Fogitos v5 — combined correctness repair", NAME).encode(),
            "arena_logging.py": replace(src.read("arena_logging.py").decode(), "            move, row = super().play(observations, clock, increment, fixed_iterations)",
                                        "            from fow_chess.cfr.learned_world import measured\n"
                                        "            prior = dict(measured)\n"
                                        "            move, row = super().play(observations, clock, increment, fixed_iterations)\n"
                                        "            row['learnedLeaves'] = {k: v-prior[k] for k, v in measured.items()}").encode(),
        }
        additions = {PREFIX + "learned_world.py": (HERE/"learned_world.py").read_bytes(),
                     PREFIX + "world_value.so": library.read_bytes(), PREFIX + "world_value.json": weights.read_bytes(),
                     "sources/fogitos/world_value.cpp": (HERE/"world_value.cpp").read_bytes()}
        assert not set(additions).intersection(src.namelist())
        for name, data in {**edits, **additions}.items():
            manifest["files"][name] = {"bytes":len(data), "sha256":hashlib.sha256(data).hexdigest()}
        manifest.update(candidate=NAME, learnedLeafParent=sha(original), learnedLeafWeights=sha(weights))
        edits["package-manifest.json"] = (json.dumps(manifest,indent=2)+"\n").encode()
        for i in src.infolist():
            dest.writestr(i, edits[i.filename] if i.filename in edits else src.read(i))
        for name, data in additions.items():
            dest.writestr(name, data)


def build(plan, out):
    parent = ROOT/plan["release"]
    weights = ROOT/plan["weights"]
    assert read(ROOT/plan["offlineReview"])["heldOut"]["passed"]
    library = out/"world_value.so"
    subprocess.run(["c++","-std=c++17","-shared","-fPIC","-O3",str(HERE/"world_value.cpp"),"-o",str(library)],
                   check=True,timeout=120)
    archive = out/"fogitos-learned-search-value-rc1.zip"
    package(parent, archive, library, weights)
    for arm, src in (("release",parent),("learned",archive)):
        d = out/arm
        d.mkdir()
        unpack(src,d/"package",sha(src))
    metrics = out/"wire.jsonl"
    receipt = wire(ROOT/plan["python"],out/"learned/package",metrics,plan["wireSeed"])
    row, = map(json.loads, metrics.read_text().splitlines())
    applied = row["learnedLeaves"]
    assert applied["batches"] > 0 and 0 < applied["changedChildren"] <= applied["scoredChildren"]
    assert read(metrics.with_suffix(".launch.json"))["candidate"] == NAME
    info = dict(archive=sha(archive),parent=sha(parent),weights=sha(weights),library=sha(library),
                wire=receipt,activation=applied)
    save(out/"qualification.json",info)
    return info
