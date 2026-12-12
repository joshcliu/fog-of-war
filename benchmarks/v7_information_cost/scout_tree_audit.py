"""Inspect the search roots that produced the four sealed cost-sensitive decisions."""
from contextlib import closing
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmarks.v7_information_cost import clock_cost as study
from benchmarks.v7_information_cost.verify_scout_exchange import exposure, referee

base = study.base
OUT = base.ROOT / "results/local-v7-scout-tree-audit-2026-11-22-v1"
RECEIPT = """
        if (forecast && std::getenv("FOW_SCOUT_AUDIT_PLY") &&
                ply(belief.states.front()) == std::atoi(std::getenv("FOW_SCOUT_AUDIT_PLY"))) {
            std::string list = "[";
            for (size_t i = 0; i < weighted.size(); ++i) {
                const auto& root = weighted[i].first;
                Metrics row;
                row.set("weight", weights[i]);
                row.text("fen", to_fen(root->board));
                for (size_t a = 0; a < actual->actions.size(); ++a) {
                    const auto name = uci(actual->actions[a]);
                    if (name == std::getenv("FOW_SCOUT_NATIVE") || name == std::getenv("FOW_SCOUT_CHOICE")) {
                        row.flag(name, !root->children.at(a)->children.empty());
                        m.set("utility" + name, actual->utilities[a]);
                    }
                }
                if(i) list += ",";
                list += row.json();
            }
            m.fields["scoutRoots"] = list + "]";
        }
"""


def last(binary, case):
    turns = case["ply"] // 2 + 1
    frames = study.frames_of(case)
    with closing(study.private_turns(binary, case["side"], case["seed"], frames, turns)) as stream:
        rows = list(stream)
    assert rows[-1][0] == case["ply"]
    return rows[-1][1]


def main():
    with base.compute_slot("Audit selected private roots after cost-sensitive choice"), TemporaryDirectory() as temp:
        src = Path(temp) / "sources"
        pins = base.read(study.OUT / "build.json")
        assert base.hash_file(study.OUT / "brain") == pins["binary"]
        shutil.copytree(study.OUT / "sources", src)
        for name, digest in pins["sources"].items():
            assert base.hash_file(src / name) == digest
        header = src / "search.hpp"
        marker = '        m.set("positions",belief.states.size());m.set("rootWorlds",actual_count);'
        header.write_text(base.replace(header.read_text(), marker, RECEIPT + marker))
        binary = Path(temp) / "brain"
        subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src / "brain.cpp", "-o", binary], check=True)
        previous = study.contested.queen.refinement.PREVIOUS
        os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable,
                          FOW_PRIOR_SCRIPT=str(previous / "inference/benchmarks/v6_tactical_sampler/server.py"),
                          OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", FOGITOS_COST_CHOICE="on")
        cases = []
        for case in base.read(study.OUT / "sealed.json")["cases"]:
            if case["native"] == case["choice"]:
                continue
            os.environ.update(FOW_SCOUT_AUDIT_PLY=str(case["ply"]), FOW_SCOUT_NATIVE=case["native"],
                              FOW_SCOUT_CHOICE=case["choice"])
            ordinary = last(study.OUT / "brain", case)
            logged = last(binary, case)
            parity = ("positions", "choice", "ordinaryMove", "iterations", "expansions", "rootWorlds", "strategy")
            assert all(ordinary[k] == logged[k] for k in parity)
            assert (logged["choice"], logged["ordinaryMove"]) == (case["choice"], case["native"])
            roots = logged["scoutRoots"]
            assert len(roots) == logged["rootWorlds"] and abs(sum(r["weight"] for r in roots) - 1.) < 1e-5
            totals = {}
            for move in (case["native"], case["choice"]):
                dangerous = [r for r in roots if exposure(referee.FowBoard(r["fen"]), move)[0]]
                totals[move] = dict(utility=logged["utility" + move], exposedRoots=len(dangerous),
                                    exposedWeight=sum(r["weight"] for r in dangerous),
                                    expandedExposed=sum(r[move] for r in dangerous),
                                    expandedTotal=sum(r[move] for r in roots))
            cases.append(dict(id=case["id"], roots=roots, actions=totals, parity={k:logged[k] for k in parity}))
        OUT.mkdir()
        base.save(OUT / "result.json", dict(cases=cases, binary=base.hash_file(binary),
                  base=base.hash_file(study.OUT / "brain"), reporter=base.hash_file(Path(__file__)),
                  openingAudit=base.hash_file(study.OUT / "sealed.json"),
                  interpretation="Post-hoc fixed-work reconstruction. Counts on all roots matching the acting private history, including carried and zero-weight roots. An expanded reply node lists all moves; a sampled full board does not itself mean the search explicitly visited its tactical reply."))
        for c in cases:
            print(c["id"], c["actions"])


if __name__ == "__main__":
    main()
