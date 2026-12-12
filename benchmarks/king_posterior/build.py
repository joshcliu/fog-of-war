"""Freeze a Linux v5 descendant from the independently qualified location model."""
from copy import copy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, read, save, sha, unpack
from benchmarks.tactical_frontier.build import SOLVER

NAME = "Fogitos King Posterior RC1"
ARCHIVE = "fogitos-king-posterior-rc1.zip"
ADAPTER = "benchmarks/misty_deadline_contract/adapter.py"
FORECAST = "results/sketch5-conditional-king-2026-11-17-v1"
RATES = "results/private-enemy-king-filter-v1/model.json"


def adapt_solver(text):
    before, marker, body = text.partition("def solve_multiroot_rust_tree(")
    assert marker
    start = "    for t in range(iterations):\n        elapsed = time.monotonic() - t_start"
    body = replace(body, start, "    import king_posterior\n    posterior = king_posterior.for_roots(root_boards, persp_white)\n" + start)
    for indent, original, params in [(20, "_gadget_weights", ", _gadget_weights"), (16, "[1.] * len(root_ids)", "")]:
        space = " " * indent
        native = f"eng.equilibrium_pass_reach_weighted(root_ids, persp_white, {original})"
        body = replace(body, space + native, space + "if posterior is None:\n" + space + "    " + native +
                       "\n" + space + "else:\n" + space + f"    posterior.apply(eng, root_ids, persp_white{params})")
    return before + marker + body


def compose(parent, archive):
    assets = ["benchmarks/conditional_king/policy.py", "benchmarks/private_danger/king_filter.py",
              "benchmarks/private_danger/predict.py"]
    with ZipFile(parent) as src, ZipFile(archive, "x") as dst:
        manifest = index(src)
        assert manifest["candidate"] == "Fogitos v5 diagnostic checkpoint — combined correctness + Idle Budget + catastrophe shortcut"
        launch = replace(src.read("launch.py").decode(), "Fogitos v5 — combined correctness repair", NAME)
        launch = replace(launch, "    import arena_logging", "    import king_posterior\n    import arena_logging")
        adapter = src.read(ADAPTER).decode()
        adapter = replace(adapter, "            obs=self.history.accept(text)", "            obs=self.history.accept(text)\n            import king_posterior\n            king_posterior.observe(text)")
        adapter = replace(adapter, "        self.accept(observations)", "        import king_posterior\n        king_posterior.begin(self)\n        self.accept(observations)")
        adapter = replace(adapter, "        self.own=chosen", "        if king_posterior.ENABLED:\n            row['kingPosterior'] = self.king_posterior.stats.copy()\n        self.own=chosen")
        changes = {SOLVER: adapt_solver(src.read(SOLVER).decode()).encode(), ADAPTER: adapter.encode(),
                   "launch.py": launch.encode(), "king_posterior.py": Path(__file__).with_name("runtime.py").read_bytes(),
                   "king-model.json": (ROOT / FORECAST / "model.json").read_bytes(),
                   "king-rates.json": (ROOT / RATES).read_bytes(), **{p:(ROOT / p).read_bytes() for p in assets}}
        new = sorted(set(changes) - manifest["files"].keys())
        for path, content in changes.items():
            if path.endswith(".py"):
                compile(content, path, "exec")
            manifest["files"][path] = dict(bytes=len(content), sha256=sha256(content).hexdigest())
        manifest.update(candidate=NAME, baseArchiveSha256=sha(parent), learnedModelSha256=sha(ROOT / FORECAST / "model.json"),
                        experimental=True, arenaValidated=False, strengthScreenComplete=False)
        changes["package-manifest.json"] = (json.dumps(manifest,indent=2) + "\n").encode()
        for entry in src.infolist():
            dst.writestr(entry, changes[entry.filename] if entry.filename in changes else src.read(entry))
        for path in new:
            entry = copy(src.getinfo("launch.py"))
            entry.filename = path
            dst.writestr(entry, changes[path])
    with ZipFile(archive) as packed:
        assert packed.testzip() is None and index(packed) == manifest and archive.stat().st_size <= 128*1024**2
        for path, data in changes.items():
            assert packed.read(path) == data
    return sha(archive)


def build(plan, out):
    archive = out / ARCHIVE
    digest = compose(ROOT / plan["archives"]["release"], archive)
    assert digest == plan["expectedArchive"]
    candidate = out / "posterior/package"
    unpack(archive, candidate, digest)
    opened = {}
    for mode, directory in (("parent",out / "release/package"), ("off",candidate), ("on",candidate)):
        log = out / (mode+"-wire.jsonl")
        with patch.dict(os.environ, {"FOGITOS_KING_POSTERIOR_DISABLED": "1" if mode=="off" else "0"}):
            wire(ROOT / plan["python"], directory, log, plan["wireSeed"])
        row, = map(json.loads, log.read_text().splitlines())
        assert ("kingPosterior" in row) == (mode=="on")
        opened[mode] = {k:row[k] for k in ("move","source","roots","digest")}
    assert opened["off"] == opened["parent"] == opened["on"]
    receipt = dict(archive=digest,wire=opened,model=sha(candidate/"king-model.json"))
    save(out / "qualification.json",receipt)
    return receipt
