"""Inspect the frozen v7 tree *after* it has chosen in the queen-sighting forks."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v7_information_cost import queen_memory as study

base = study.base
OUT = base.ROOT / "results/local-v7-queen-tree-audit-2026-11-22-v1"
# Receipts only. No additional solve, evaluation calls, RNG draws or tree expansion.
DIAGNOSTIC = """
        if (me && ply(belief.states.front()) == 8) {
            for (size_t a = 0; a < actual->actions.size(); ++a) {
                std::string action = uci(actual->actions[a]);
                if (action != "d1e2" && action != "e4c3") continue;
                Metrics receipt;
                receipt.set("utility", actual->utilities[a]);
                receipt.set("policy", actual->rm.strategy[a]);
                int queens = 0, expanded = 0, capture_listed = 0, recapture_listed = 0;
                double queen_mass = 0, expanded_mass = 0, take_mass = 0;
                for (size_t i = 0; i < weighted.size(); ++i) {
                    const auto& root = weighted[i].first;
                    if (!(root->board.pieces[4] & root->board.colors[false] & bit(35))) continue;
                    ++queens;
                    queen_mass += weights[i];
                    const auto& reply = root->children.at(a);
                    if (reply->children.empty()) continue;
                    ++expanded;
                    expanded_mass += weights[i];
                    for (size_t b = 0; b < reply->info->actions.size(); ++b) {
                        if (uci(reply->info->actions[b]) != "d5e4") continue;
                        ++capture_listed;
                        take_mass += weights[i] * reply->info->rm.strategy[b];
                        const auto& ours = reply->children.at(b);
                        if (ours->children.empty()) continue;
                        for (const auto& move : ours->info->actions)
                            if (uci(move) == "e2e4") ++recapture_listed;
                    }
                }
                receipt.set("queenOnD5", queens); receipt.set("queenMass", queen_mass);
                receipt.set("opponentExpanded", expanded); receipt.set("expandedMass", expanded_mass);
                receipt.set("captureListed", capture_listed); receipt.set("capturePolicyMass", take_mass);
                receipt.set("recaptureListed", recapture_listed);
                m.fields[action] = receipt.json();
            }
        }
"""


def build():
    pins = base.read(study.OUT / "inputs.json")
    release = base.read(base.ROOT / "submission/selected/current.json")
    archive = base.ROOT / release["archive"]
    assert base.hash_file(archive) == release["sha256"]
    assert pins["native"] == base.hash_file(base.OUT / "pristine")
    src = OUT / "source"
    src.mkdir()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (src / Path(name).name).write_bytes(z.read(name))
        for name in ("0.npz", "1.npz"):
            assert (base.MODEL / name).read_bytes() == z.read("model/" + name)
    search = src / "search.hpp"
    marker = 'Metrics m;m.text("implementation","cpp");'
    search.write_text(base.replace(search.read_text(), marker, marker + DIAGNOSTIC))
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", str(src / "brain.cpp"), "-o", str(OUT / "probe")], check=True)
    base.save(OUT / "build.json", dict(archive=release["sha256"], binary=base.hash_file(OUT / "probe"),
              engine=base.hash_file(base.ENGINE), runner=base.hash_file(Path(__file__)), inputs=pins))


def inspect(seed, history):
    origin = study.OUT / f"{seed}-{history}-d1e2"
    frames = json.loads(gzip.decompress((origin / "continuation.json.gz").read_bytes()))["frames"][:9]
    assert len(frames) == 9
    worker = base.player.Worker(SimpleNamespace(brain=str(OUT / "probe"), engine=str(base.ENGINE),
                                seed=seed, rounds=24), "candidate", "w")
    try:
        for ply in range(0, 9, 2):
            end = time.monotonic() + 90
            views = [f["white"] for f in frames[max(0, ply-1):ply+1]]
            ack = frames[ply-1]["move"] if ply else "-"
            worker.send(base.player.wire(1+ply//2, ack, "-", frames[ply]["clocks"][0], end, views))
            event = worker.read(end)
            assert event and event["seq"] == 1+ply//2
    finally:
        worker.close()
    original = base.read(origin / "ordinary.json")
    assert all(event[k] == v for k, v in original.items())
    return dict(seed=seed, history=history, ordinary=original,
                actions={m:event[m] for m in study.ACTIONS})


def main():
    with base.compute_slot(OUT.name):
        OUT.mkdir()
        base.save(OUT / "design.json", dict(source=str(study.DESIGN.relative_to(base.ROOT)),
            question="Did the actual root include the queen on d5, expand responses to Qe2, and reach the Qxe4 recapture?",
            seeds=study.SEEDS, histories=[0,1], scope="Retrospective read-only audit of the same eight decisions; no independent strength test.",
            stop="Require exact parity of final move, strategy, iterations and board metrics with every original game."))
        build()
        os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable, FOW_PRIOR_SCRIPT=str(study.refinement.PREVIOUS / "inference/benchmarks/v6_tactical_sampler/server.py"),
                          OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
        base.save(OUT / "result.json", [inspect(s, h) for h in (0, 1) for s in study.SEEDS])


if __name__ == "__main__":
    main()
