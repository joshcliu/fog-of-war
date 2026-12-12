"""Add support-aware root selection to the pinned King Posterior RC1 package."""
from copy import copy
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
from benchmarks.king_posterior import build as parent
from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, read, save, sha, unpack

NAME = "Fogitos King Support RC1"
ARCHIVE = "fogitos-king-support-rc1.zip"
ENGINE = "correctness/source/src/fow_chess/engine_v2.py"
PROBE = "benchmarks/king_support/playing_probe.py"


def compose(source, dest):
    with ZipFile(source) as old, ZipFile(dest, "x") as archive:
        manifest = index(old)
        assert manifest["candidate"] == parent.NAME
        def content(name):
            return old.read(name).decode()
        engine = "            fens = self.enumerator.sample_root_fens(n=i_sample_size, rng=self.rng)"
        roots = replace(content(ENGINE), engine, engine + """
            import king_support, king_posterior
            fens = king_support.choose(self, _bounded.CURRENT, fens, king_posterior._active)""")
        tracking = replace(content("king_posterior.py"), "        self.stats = dict(solves=0,", "        self.support_weights = None\n        self.stats = dict(solves=0,")
        tracking = replace(tracking, "        assert self.white == white", """        assert self.white == white
        if self.support_weights is not None:
            import king_support
            return king_support.for_boards(self, boards, white, ChanceWeights)""")
        adapter = replace(content(parent.ADAPTER), "        if king_posterior.ENABLED:", """        import king_support
        if king_support.ENABLED:
            row["kingSupport"] = getattr(turn, "king_support", None)
        if king_posterior.ENABLED:""")
        changes = {ENGINE: roots.encode(), "king_posterior.py": tracking.encode(), parent.ADAPTER: adapter.encode(),
                   "launch.py": replace(content("launch.py"), parent.NAME, NAME).encode(),
                   "king_support.py": Path(__file__).with_name("playing.py").read_bytes()}
        for src in ("benchmarks/king_support/proposal.py", "benchmarks/private_danger/histogram.py"):
            changes[src] = (ROOT / src).read_bytes()
        added = sorted(changes.keys() - manifest["files"].keys())
        for name, data in changes.items():
            compile(data, name, "exec")
            manifest["files"][name] = dict(sha256=sha256(data).hexdigest(), bytes=len(data))
        manifest.update(candidate=NAME, baseArchiveSha256=sha(source), experimental=True,
                        strengthScreenComplete=False, arenaValidated=False)
        changes["package-manifest.json"] = (json.dumps(manifest,indent=2)+"\n").encode()
        for entry in old.infolist():
            archive.writestr(copy(entry), changes[entry.filename] if entry.filename in changes else old.read(entry))
        for name in added:
            entry = copy(old.getinfo("launch.py"))
            entry.filename = name
            archive.writestr(entry, changes[name])
    with ZipFile(dest) as archive:
        assert archive.testzip() is None and index(archive) == manifest
        assert dest.stat().st_size < 128 * 1024**2
    return sha(dest)


def build(plan, out):
    import subprocess
    source = ROOT / plan["archives"]["rerank"]
    dest = out / ARCHIVE
    digest = compose(source, dest)
    assert digest == plan["expectedArchive"]
    candidate = out / "support/package"
    unpack(dest, candidate, digest)
    records = {}
    for mode, directory in (("parent",out/"rerank/package"),("off",candidate),("on",candidate)):
        log = out / (mode+"-wire.jsonl")
        with patch.dict(os.environ, {"FOGITOS_KING_SUPPORT_DISABLED":"1" if mode=="off" else "0"}):
            wire(ROOT / plan["python"], directory, log, plan["wireSeed"])
        row, = map(json.loads, log.read_text().splitlines())
        assert ("kingSupport" in row) == (mode == "on")
        records[mode] = {k:row[k] for k in ("move","source","roots","digest")}
    assert records["parent"] == records["off"] == records["on"]
    subprocess.run([ROOT/plan["python"], "-I", "-S", "-B", ROOT/PROBE, candidate,
                    ROOT/plan["fixture"], out/"ambiguous-fixture.json"], check=True, timeout=180)
    receipt = dict(archive=digest, wire=records, fixture=read(out/"ambiguous-fixture.json"))
    save(out/"qualification.json",receipt)
    return receipt
