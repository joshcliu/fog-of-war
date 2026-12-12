"""Freeze a standalone Linux checkpoint on the verified Live Belief payload."""
import copy
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, read, save, sha, unpack

NAME = "Fogitos Tactical Frontier RC1"
ARCHIVE = "fogitos-tactical-frontier-rc1.zip"
SOLVER = "correctness/source/src/fow_chess/cfr/gt_cfr.py"
CLOCK = "benchmarks/misty_idle_budget/policy.py"


def solver(source):
    source = replace(source, "    eng, node_id: int, stockfish_eval, perspective, rules, persp_white: bool\n) -> int:",
                     "    eng, node_id: int, stockfish_eval, perspective, rules, persp_white: bool, frontier=None, root_index=None\n) -> int:")
    source = replace(source, "    eng.seed_expansion(node_id, values, persp_white)\n    return len(children)",
                     "    eng.seed_expansion(node_id, values, persp_white)\n    if frontier is not None:\n        frontier.observe(root_index, board, children, values, persp_white)\n    return len(children)")
    source = replace(source, "    expansions_done = 0\n    root_sizes: list[int] = []",
                     "    import tactical_frontier\n    frontier = tactical_frontier.Frontier() if tactical_frontier.ENABLED else None\n    expansions_done = 0\n    root_sizes: list[int] = []")
    source = replace(source, "sz += _rust_expand_and_seed(eng, rid, stockfish_eval, perspective, rules, persp_white)",
                     "sz += _rust_expand_and_seed(eng, rid, stockfish_eval, perspective, rules, persp_white, frontier, len(root_sizes))")
    source = replace(source, "                added = _rust_expand_and_seed(eng, leaf, stockfish_eval, perspective, rules, persp_white)",
                     "                if frontier is not None:\n                    leaf = frontier.choose(best_i, leaf, eng)\n                added = _rust_expand_and_seed(eng, leaf, stockfish_eval, perspective, rules, persp_white, frontier, best_i)")
    compile(source,SOLVER,"exec")
    return source


def compose(parent, archive):
    with ZipFile(parent) as src, ZipFile(archive,"x") as dst:
        manifest=index(src)
        files=manifest["files"]
        old=src.read(CLOCK).decode()
        clock=replace(old,"        before = self.enum.native.live_exclusions()",
                       "        import tactical_frontier\n        tactical_frontier.reset()\n        before = self.enum.native.live_exclusions()")
        clock=replace(clock,"            return move, row", "            if tactical_frontier.ENABLED:\n                row['tacticalFrontier'] = dict(tactical_frontier.counts)\n            return move, row")
        launch=replace(src.read("launch.py").decode(),"Fogitos Live Belief RC1",NAME)
        launch=replace(launch, "    sys.dont_write_bytecode = True",
                       '    sys.dont_write_bytecode = True\n    import tactical_frontier\n    tactical_frontier.ENABLED = os.environ.get("FOGITOS_FRONTIER_DISABLED") != "1"')
        guide=Path(__file__).with_name("README-package.md")
        changes={SOLVER:solver(src.read(SOLVER).decode()).encode(),CLOCK:clock.encode(),"launch.py":launch.encode(),
                 "README.md":guide.read_bytes(),"tactical_frontier.py":Path(__file__).with_name("frontier.py").read_bytes()}
        assert "tactical_frontier.py" not in files
        for n,data in changes.items():
            if n.endswith(".py"):
                compile(data,n,"exec")
            files[n]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=NAME,baseArchiveSha256=sha(parent),experimental=True,arenaValidated=False,strengthScreenComplete=False)
        changes["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
        for entry in src.infolist():
            dst.writestr(entry,changes[entry.filename] if entry.filename in changes else src.read(entry))
        entry=copy.copy(src.getinfo("thp_policy.py"))
        entry.filename="tactical_frontier.py"
        dst.writestr(entry,changes[entry.filename])
    with ZipFile(archive) as z:
        assert z.testzip() is None and index(z)==manifest and archive.stat().st_size<=128*1024**2
    return sha(archive)


def build(plan,out):
    from benchmarks.tactical_frontier import qualification
    qualification.fixtures()
    archive=out/ARCHIVE
    digest=compose(ROOT/plan["archives"]["parent"],archive)
    with ZipFile(archive) as packed:
        assert hashlib.sha256(packed.read("package-manifest.json")).hexdigest()==plan["expectedPackageManifest"]
    playing=out/"frontier/package"
    unpack(archive,playing,digest)
    py=ROOT/plan["python"]
    recorded={}
    for label,directory in (("original",out/"parent/package"),("disabled",playing),("enabled",playing)):
        log=out/(label+"-wire.jsonl")
        with patch.dict(os.environ,{"FOGITOS_FRONTIER_DISABLED":"1" if label=="disabled" else "0"}):
            wire(py,directory,log,plan["wireSeed"])
        row,=map(json.loads,log.read_text().splitlines())
        assert ("tacticalFrontier" in row)==(label=="enabled") and "liveBelief" in row
        recorded[label]={k:row[k] for k in ("move","source","roots","currentWorlds","digest")}
    assert recorded["original"]==recorded["disabled"]
    result=dict(archive=digest,wire=recorded,fixtures=True)
    save(out/"qualification.json",result)
    return result
