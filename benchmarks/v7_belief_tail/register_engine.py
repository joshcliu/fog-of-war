"""Freeze replay origins by historical measurements before candidate implementation."""
from collections import defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def roster():
    census = json.loads((ROOT / "results/local-v7-belief-tail-2026-11-23-v1/census.json").read_bytes())
    fields = sorted(census["fields"])
    groups = defaultdict(list)
    for field in fields:
        for path in sorted((ROOT / "results" / field / "match").glob("*-ordinary-*/spec.json")):
            spec = json.loads(path.read_bytes())
            side = spec["color"]
            with gzip.open(path.with_name(side + ".jsonl.gz"), "rt") as log:
                rows = [json.loads(line) for line in log]
            eligible = set()
            for row in rows:
                seconds = row.get("beliefSeconds", 0)
                turn = row["decision"]
                if turn < 6 or turn > 30 or row.get("reserveAttempts") != 0 or row.get("decisionSource") != "search":
                    continue
                over = row.get("overflowUpdates")
                if rows[turn - 2].get("overflowUpdates") != 0 or not row.get("positions"):
                    continue
                if seconds > 10:
                    group = "overflow" if over == 1 else "belowCap"
                elif .01 <= seconds <= .5 and over == 0:
                    group = "ordinary"
                else:
                    continue
                if group in eligible:
                    continue
                eligible.add(group)
                groups[group, side].append(dict(folder=str(path.parent.relative_to(ROOT)), side=side, turn=turn,
                    group=group, seed=spec[side+"Seed"], archivedSeconds=seconds, positions=row["positions"],
                    overflows=over, reserve=row["reserveBoards"]))
    rng = random.Random(2026112305)
    cases, used = [], set()
    for group in ("overflow", "belowCap", "ordinary"):
        for side in ("white", "black"):
            pool = sorted(groups[group, side], key=lambda c: c["folder"])
            rng.shuffle(pool)
            accepted = 0
            for case in pool:
                if case["folder"] in used:
                    continue
                used.add(case["folder"])
                cases.append(case)
                accepted += 1
                if accepted == 2:
                    break
            assert accepted == 2
    for i, case in enumerate(cases):
        replay = ROOT / case["folder"] / "replay.json.gz"
        case.update(replaySha=sha256(replay.read_bytes()).hexdigest(),
                    specSha=sha256(replay.with_name("spec.json").read_bytes()).hexdigest())
        # Two rounds per case, reversing the paired order. Each case gets its own CPU.
        order = ["frozen", "compiled", "batch", "collector", "combined"]
        rng.shuffle(order)
        case["order"] = order + order[::-1]
    return cases


if __name__ == "__main__":
    plan = dict(id="sketch5-v7-exact-belief-engine-2026-11-23-v1",
        frozen="results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/sources/belief.cpp",
        frozenSha="87f9c4c4e4f82ec7fd057548e509f6cff49bf511e8003453df54595c0e2f7dfa",
        cases=roster(), hypothesis="Share slider geometry across correlated parent boards and batch distinct survivors by rank after overflow. Preserve the original below-cap hash-table traversal. Test the compiled predicate alone and each intervention on top of it.",
        inputs="Twelve independent game prefixes, balanced by seat within group, no previous overflow or reserve recovery. First eligible turn of its group in each game. Class is defined by archived timing. No resampling on error. Replay only private observations and own moves. Record complete prefixes including index setup and final commitments.",
        resources="Twelve parallel one-core cases maximum, one physical core per case; sequential modes and reversed order on each core. Limit each process to 6 GiB, report maximum RSS. No GPUs.",
        gate="Zero ordered active/reserve digest, counter, published result or private-input disagreements at every operation against frozen, and frozen endpoint must match archived counts. Combined is the primary challenger. Require total mean target-phase seconds on archived >10s cases <=50% of frozen, faster in each tail stratum, and ordinary prefix time <=105% of frozen. Compare to compiled to identify new gains. Forked game tests require fixed-work search parity, memory within limits, and passing replay gate. Support-changing recovery is a separate study.")
    target = HERE / "engine-protocol.json"
    encoded = json.dumps(plan, indent=2) + "\n"
    if target.exists() and target.read_text() != encoded:
        raise ValueError("Protocol already locked")
    target.write_text(encoded)
    print([(c["group"], c["turn"], c["positions"]) for c in plan["cases"]])
