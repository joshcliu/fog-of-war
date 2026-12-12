"""Package the revised expansion scheduler from an immutable Tactical Frontier archive."""
from copy import copy
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, save, sha, unpack
from benchmarks.tactical_frontier.build import CLOCK, SOLVER
from benchmarks.threat_reply.qualification import fixtures

NAME = "Fogitos Threat Reply RC1"
ARCHIVE = "fogitos-threat-reply-rc1.zip"
MODULE = "threat_reply.py"


def compose(parent, archive):
    with ZipFile(parent) as src, ZipFile(archive, "x") as dst:
        manifest = index(src)
        assert manifest["candidate"] == "Fogitos Tactical Frontier RC1"
        launch = replace(src.read("launch.py").decode(), manifest["candidate"], NAME)
        launch = replace(launch, "    import tactical_frontier",
                         '    import threat_reply\n    threat_reply.ENABLED = os.environ.get("FOGITOS_THREAT_REPLY_DISABLED") != "1"\n    import tactical_frontier')
        solver = replace(src.read(SOLVER).decode(), "    expansions_done = 0\n    root_sizes: list[int] = []",
                         "    import threat_reply\n    if threat_reply.ENABLED and frontier is not None:\n        frontier = threat_reply.ThreatReply(frontier)\n    expansions_done = 0\n    root_sizes: list[int] = []")
        clock = replace(src.read(CLOCK).decode(), "        tactical_frontier.reset()",
                        "        tactical_frontier.reset()\n        import threat_reply\n        threat_reply.reset()")
        clock = replace(clock, "            return move, row",
                        "            if threat_reply.ENABLED:\n                row['threatReply'] = dict(threat_reply.counts)\n            return move, row")
        updates = {SOLVER: solver.encode(), CLOCK: clock.encode(), "launch.py": launch.encode(),
                   MODULE: Path(__file__).with_name("scheduler.py").read_bytes(),
                   "README.md": Path(__file__).with_name("README-package.md").read_bytes()}
        assert MODULE not in manifest["files"]
        for name, data in updates.items():
            if name.endswith(".py"):
                compile(data, name, "exec")
            manifest["files"][name] = dict(bytes=len(data), sha256=sha256(data).hexdigest())
        manifest.update(candidate=NAME, baseArchiveSha256=sha(parent), arenaValidated=False,
                        experimental=True, strengthScreenComplete=False)
        updates["package-manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
        for entry in src.infolist():
            dst.writestr(entry, updates[entry.filename] if entry.filename in updates else src.read(entry))
        entry = copy(src.getinfo("tactical_frontier.py"))
        entry.filename = MODULE
        dst.writestr(entry, updates[MODULE])
    with ZipFile(archive) as packed:
        assert packed.testzip() is None and index(packed) == manifest
        assert archive.stat().st_size <= 128 * 1024**2
    return sha(archive)


def build(plan, output):
    fixtures()
    archive = output / ARCHIVE
    digest = compose(ROOT / plan["archives"]["tactical"], archive)
    assert digest == plan["expectedArchive"]
    candidate = output / "threat/package"
    unpack(archive, candidate, digest)
    opened = {}
    for mode, directory in (("parent", output / "tactical/package"), ("off", candidate), ("on", candidate)):
        log = output / (mode + "-wire.jsonl")
        with patch.dict(os.environ, {"FOGITOS_THREAT_REPLY_DISABLED": "1" if mode == "off" else "0"}):
            wire(ROOT / plan["python"], directory, log, plan["wireSeed"])
        row, = map(json.loads, log.read_text().splitlines())
        assert ("threatReply" in row) == (mode == "on") and "tacticalFrontier" in row
        opened[mode] = {key: row[key] for key in ("move", "source", "roots", "digest")}
    assert opened["parent"] == opened["off"]
    receipt = dict(archive=digest, fixtures=True, wire=opened)
    save(output / "qualification.json", receipt)
    return receipt
