"""Measure the full cost of making tactical queries from the live Rust container."""
from pathlib import Path
import gzip
import json
import platform
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.world_masks import K, Library, WorldIndex
from benchmarks.full_belief.build_packed_masks import PLAN
from benchmarks.submission_composition.study import read, save, sha


class PackedIndex(WorldIndex):
    def __init__(self, snapshot):
        self.side, size, own, data = snapshot
        self.own = list(own)
        self.king = self.own.index(K)
        self.all = (1 << size) - 1
        stride = ((size + 63) // 64) * 8
        assert len(data) == 448 * stride
        view = memoryview(data)
        self.sets = [[int.from_bytes(view[(r*64+s)*stride:(r*64+s+1)*stride], "little")
                      for s in range(64)] for r in range(7)]


def check_guards(cls):
    board = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
    a = cls([board], True, 8, 1)
    g = a.stats()[5]
    assert a.current_attack_planes(0, g, 0.) is None
    assert a.current_attack_planes(1, g, 1.) is None
    assert a.current_attack_planes(0, g+1, 1.) is None
    assert a.current_attack_planes(0, g, 1.) is not None
    assert cls([], True, 8, 1).current_attack_planes(0, 0, 1.) is None
    a.append(True, (4, 5, 0), 0, [0]*12, -1, -1)
    assert a.current_attack_planes(1, a.stats()[5], 1.) is None
    assert a.current_attack_planes(0, g, 1.) is None
    for bad in ("4k3/8/8/8/8/8/8/3K4 w - - 0 1", board.replace(" w ", " b ")):
        b = cls([board, bad], True, 8, 1)
        try:
            b.current_attack_planes(0, b.stats()[5], 1.)
        except ValueError:
            continue
        raise AssertionError("inconsistent input accepted")


def measure(cls, lib, fens, moves, reverse):
    side = fens[0].split()[1] == "w"
    t0 = time.perf_counter_ns()
    state = cls(fens, side, 262144, 1)
    init_ms = (time.perf_counter_ns()-t0)/1e6
    size = state.size()
    original = state.stats()
    assert size == len(fens) and state.finished()
    records = {}
    timings = dict(reconstructMs=init_ms)
    for method in (("direct", "fen") if reverse else ("fen", "direct")):
        start = time.perf_counter_ns()
        if method == "direct":
            endpoint, generation = state.endpoint(), state.stats()[5]
            snapshot = state.current_attack_planes(endpoint, generation, 1.)
            if snapshot is None:
                raise RuntimeError(f"direct export unavailable with {size} boards")
            export = time.perf_counter_ns()
            index = PackedIndex(snapshot)
        else:
            exported = state.get_by_index(list(range(size)))
            export = time.perf_counter_ns()
            index = WorldIndex(lib, exported)
        built = time.perf_counter_ns()
        scores = index.counts(moves)
        end = time.perf_counter_ns()
        timings.update({method+"TotalMs": (end-start)/1e6, method+"ExportMs": (export-start)/1e6,
                        method+"ConvertMs": (built-export)/1e6, method+"QueryMs": (end-built)/1e6})
        records[method] = (index, scores)
    direct, reference = (records[m][0] for m in ("direct", "fen"))
    assert direct.side == reference.side and list(direct.own) == reference.own
    assert direct.sets == reference.sets and np.array_equal(records["direct"][1], records["fen"][1])
    assert original == state.stats() and state.endpoint() == 0
    return dict(n=size, moves=len(moves), **timings)


def main():
    plan = read(PLAN)
    out = ROOT/"results"/plan["id"]
    prior = ROOT/plan["parent"]
    source = ROOT/plan["source"]
    binary_dir = ROOT/".build"/plan["id"]/"native"
    sys.path.insert(0, str(binary_dir))
    import fow_rust
    assert sha(next((binary_dir/"fow_rust").glob("*.so"))) == read(out/"build.json")["native"]
    assert sha(prior/"world-masks.so") == read(prior/"review.json")["binary"]
    lib = Library(prior/"world-masks.so")
    check_guards(fow_rust.BoundedBelief)
    pins = read(prior/"inputs.json")
    rows = []
    with (out/"timings.jsonl").open("x") as stream:
        for case in read(source/"protocol.json")["cases"]:
            folder = source/case["id"]
            capture = folder/"capture.json"
            assert sha(capture) == pins[str(capture.relative_to(ROOT))]
            for sample in read(capture):
                if not sample["size"]:
                    continue
                pool = folder/sample["pool"]
                assert sha(pool) == sample["sha256"] == pins[str(pool.relative_to(ROOT))]
                with gzip.open(pool, "rt") as f:
                    fens = f.read().splitlines()
                assert len(fens) == sample["size"]
                row = dict(case=case["id"], ply=sample["ply"],
                           **measure(fow_rust.BoundedBelief, lib, fens, sample["moves"], len(rows)%2))
                rows.append(row)
                stream.write(json.dumps(row)+"\n")
                stream.flush()
    assert len(rows) == 94
    groups = {}
    for key, group in (("all", rows), ("8k-64k", [r for r in rows if 8192<=r["n"]<=65536]),
                       ("above64k", [r for r in rows if r["n"]>65536])):
        times = {k: float(np.median([r[k] for r in group])) for k in group[0] if k.endswith("Ms")}
        groups[key] = dict(n=len(group), median=times, p95DirectMs=float(np.percentile(
            [r["directTotalMs"] for r in group], 95)), pairedSpeedup=float(np.median(
            [r["fenTotalMs"]/r["directTotalMs"] for r in group])))
    group = groups["8k-64k"]
    output = dict(passed=group["p95DirectMs"]<=250 and group["pairedSpeedup"]>=2,
                  groups=groups, positions=len(rows), worldMoves=sum(r["n"]*r["moves"] for r in rows),
                  host=platform.platform(), protocol=sha(PLAN), grader=sha(Path(__file__)),
                  timings=sha(out/"timings.jsonl"), parentPins=sha(prior/"inputs.json"))
    save(out/"review.json", output)
    print(json.dumps(output))


if __name__ == "__main__":
    with compute_slot("local packed-belief export and all-move audits"):
        main()
