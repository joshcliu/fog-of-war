"""Measure how often frozen V6 initializes a fresh opponent history on archived moves."""
import gzip
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot

ARCHIVE = ROOT / "results/sketch5-v6-belief-parallel-playing-2026-11-21-v1"
FROZEN = "/results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain"


def summarize(rows):
    return dict(searchTurns=len(rows), anyFresh=sum(f > 0 for f, _ in rows),
                multipleFresh=sum(f > 1 for f, _ in rows), allFresh=sum(f == n for f, n in rows),
                medianFreshFraction=statistics.median(f/n for f, n in rows),
                freshRoots=sum(f for f, _ in rows), currentInfoSetRoots=sum(n for _, n in rows))


def run(out):
    roster = json.loads((ARCHIVE / "match-fixtures.json").read_bytes())
    assert len({s["id"] for s in roster}) == len(roster) == 100
    per_phase = defaultdict(list)
    omitted = Counter()
    source = hashlib.sha256()
    missing_final = 0
    for spec in sorted(roster, key=lambda s:s["id"]):
        game = ARCHIVE / "match" / spec["id"]
        side = "white" if spec["color"] == "black" else "black"
        i = int(side == "black")
        paths = [game/"receipt.json", game/(side+".jsonl.gz"), game/"replay.json.gz"]
        receipt_bytes, trace_bytes, replay_bytes = [p.read_bytes() for p in paths]
        for path, payload in zip(paths, (receipt_bytes, trace_bytes, replay_bytes), strict=True):
            source.update(str(path.relative_to(ROOT)).encode() + b"\0" + hashlib.sha256(payload).digest())
        command = json.loads(receipt_bytes)["commands"][i]
        assert command[command.index("--brain")+1].endswith(FROZEN)
        replay = json.loads(gzip.decompress(replay_bytes))
        moves = [f["move"] for f in replay["frames"][i+1::2]]
        trace = list(map(json.loads, gzip.decompress(trace_bytes).splitlines()))
        assert 0 <= len(moves)-len(trace) <= 1 and [r["move"] for r in trace] == moves[:len(trace)]
        missing_final += len(moves)-len(trace)
        for row in trace:
            if row["decisionSource"] != "search":
                omitted[row["decisionSource"]] += 1
                continue
            fresh, total = row["freshWorlds"], row["rootWorlds"]
            assert 0 <= fresh <= total and total > 0
            assert fresh + row["carriedWorlds"] - row["offPathWorlds"] == total
            turn = row["decision"]
            phase = "turns1to5" if turn <= 5 else "turns6to20" if turn <= 20 else "turn21onward"
            per_phase[phase].append((fresh, total))
    record = dict(games=len(roster), archivedFrozenSeatOnly=True, sourceDigest=source.hexdigest(),
                  overall=summarize(sum(per_phase.values(), [])),
                  byOwnTurn={phase:summarize(rows) for phase,rows in per_phase.items()},
                  nonsearch=dict(omitted), finalMovesWithoutTelemetry=missing_final)
    with out.open("x") as f:
        json.dump(record, f, indent=2)
        f.write("\n")
    print(json.dumps(record))


if __name__ == "__main__":
    with compute_slot("Historical opponent-memory coverage on the submitted V6 seat"):
        run(Path(sys.argv[1]))
