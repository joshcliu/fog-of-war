"""Price the next v7 belief update after two information-asymmetric opening routes."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from benchmarks.compute_slot import ROOT, compute_slot
from benchmarks.v6_opening_plans.transpositions import prefix
from benchmarks.v7_compiled_view.study import release_belief
sys.path.insert(0, str(ROOT / "agent"))
from reference.native import NativeBelief
from referee import chess

ORIGINS = ROOT / "results/local-v6-private-transpositions-2026-11-19-v1"
OUT = ROOT / "results/local-v7-information-cost-replay-2026-11-22-v1.json"


def apply_packets(pool, packets):
    start = perf_counter_ns()
    examined = []
    for packet in packets:
        if packet.startswith("move "):
            pool.record_move(chess.Move.from_uci(packet.split()[1]))
        else:
            pool.observe(packet)
            examined.append(pool.lib.fb_generated(pool.handle))
    elapsed = (perf_counter_ns() - start) / 1e9
    return dict(seconds=elapsed, lastObservationCandidates=examined[-1],
                allObservationCandidates=sum(examined), retained=len(pool.positions))


def replay(lib, initial, extension):
    pool = NativeBelief(chess.BLACK, capacity=4_000_000, library=lib)
    try:
        return dict(prefix=apply_packets(pool, initial), following=apply_packets(pool, extension))
    finally:
        pool.close()


def summarize(repetitions):
    summary = {}
    for segment in ("prefix", "following"):
        rows = [r[segment] for r in repetitions]
        counts = [{k: v for k, v in r.items() if k != "seconds"} for r in rows]
        assert all(c == counts[0] for c in counts)
        summary[segment] = dict(**counts[0], medianSeconds=median(r["seconds"] for r in rows))
    summary["medianTotalSeconds"] = median(r["prefix"]["seconds"] + r["following"]["seconds"]
                                           for r in repetitions)
    return summary


def run_case(case, source_hashes, lib):
    src = ROOT / case["archive"]
    assert hashlib.sha256(src.read_bytes()).hexdigest() == source_hashes[case["archive"]]
    opener = gzip.open if src.suffix == ".gz" else open
    with opener(src, "rt") as stream:
        frames = json.load(stream)["frames"]
    n = len(case["factual"])
    assert case["side"] == "black" and n == 7
    assert [f["move"] for f in frames[1:n+1]] == case["factual"]
    following = tuple(f["move"] for f in frames[n+1:n+3])
    assert len(following) == 2
    start = {arm: prefix(tuple(case[arm])) for arm in ("narrow", "wide")}
    end = {arm: prefix(tuple(case[arm]) + following) for arm in start}
    for states in (start, end):
        a, b = states["narrow"], states["wide"]
        assert a["fen"] == b["fen"] and a["ledger"] == b["ledger"]
        assert a["streams"]["white"] == b["streams"]["white"]
    initial = {arm: s["streams"]["black"] for arm, s in start.items()}
    extensions = {arm: end[arm]["streams"]["black"][len(seq):] for arm, seq in initial.items()}
    assert extensions["narrow"] == extensions["wide"] and len(extensions["narrow"]) == 3
    for arm in start:
        replay(lib, initial[arm], extensions[arm])  # unmeasured warmup
    runs = defaultdict(list)
    for pair in range(8):
        order = ("wide", "narrow") if pair % 2 else ("narrow", "wide")
        for arm in order:
            runs[arm].append(replay(lib, initial[arm], extensions[arm]))
    return dict(archive=case["archive"], priorDiagrams=case["diagrams"], followingMoves=following,
                narrowMoves=case["narrow"], wideMoves=case["wide"],
                measurements=runs, summary={arm: summarize(rows) for arm, rows in runs.items()})


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    plan = json.loads((ROOT / "benchmarks/v7_compiled_view/protocol.json").read_bytes())
    source = release_belief(plan)
    assert hashlib.sha256(source).hexdigest() == plan["beliefSha256"]
    selected = ORIGINS / "selected.json"
    cases = json.loads(selected.read_bytes())
    assert len(cases) == 4
    hashes = json.loads((ORIGINS / "source-hashes.json").read_bytes())
    with TemporaryDirectory() as temp:
        cpp, lib = Path(temp) / "belief.cpp", Path(temp) / "belief.so"
        cpp.write_bytes(source)
        subprocess.run(["c++", "-O3", "-std=c++17", "-shared", "-fPIC", cpp, "-o", lib], check=True)
        results = [run_case(case, hashes, lib) for case in cases]
    report = dict(platform=platform.platform(), archiveSha=plan["archiveSha256"], beliefSha=plan["beliefSha256"],
                  selectionSha=hashlib.sha256(selected.read_bytes()).hexdigest(),
                  protocolSha=hashlib.sha256(Path(__file__).with_name("design.md").read_bytes()).hexdigest(),
                  implementationSha=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), cases=results)
    with OUT.open("x") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print(json.dumps([r["summary"] for r in results]))


if __name__ == "__main__":
    with compute_slot("Price asymmetric private histories using submitted v7"):
        main()
