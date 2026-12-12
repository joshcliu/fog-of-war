"""Audit both clocks, outcomes, player commands, and the paired 200-game score."""

from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from benchmarks.v7_belief_tail.engine_study import save

ROOT = Path(__file__).resolve().parents[2]
PLAN = Path(__file__).with_name("match-200-protocol.json")


def read(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as f:
        return json.load(f)


def main():
    p = read(PLAN)
    d = ROOT / p["output"]
    final = read(d / "result.json")
    rows = read(d / "match-roster.json")
    assert final["games"] == len(rows) == 200 and len({r["id"] for r in rows}) == 200
    totals = defaultdict(Counter)
    banks = defaultdict(list)
    times = defaultdict(list)
    iterations = defaultdict(list)
    search_seconds = defaultdict(list)
    pairs = defaultdict(dict)
    state = defaultdict(list)
    openings = set()
    exhaustion_scores = defaultdict(Counter)
    for spec in rows:
        folder = d / "match" / spec["id"]
        g = read(folder / "replay.json.gz")
        receipt = read(folder / "receipt.json")
        audited = read(folder / "audited.json")
        frames = g["frames"]
        assert frames[0]["clocks"] == [180, 180]
        assert spec["opening"] == [f["move"] for f in frames[1:5]]
        openings.add(tuple(spec["opening"]))
        empty_by_arm = {}
        for i, s in enumerate(("white", "black")):
            arm = "new" if spec["color"] == s else "old"
            cmd = receipt["commands"][i]
            assert ("FOGITOS_EXACT_BELIEF=1" in cmd) == (arm == "new")
            assert "FOW_TACTICAL32=tactical" in cmd
            brain = cmd[cmd.index("--brain") + 1]
            expected = p["output"] if arm == "new" else p["frozenExperiment"]
            assert brain.endswith("/" + expected + "/brain")
            with gzip.open(folder / (s + ".jsonl.gz"), "rt") as f:
                logs = list(map(json.loads, f))
            accepted = frames[i + 1 :: 2]
            # The referee can stop a terminal actor just after stdout, before its metrics flush.
            assert (
                len(accepted) - 1
                <= len(logs)
                <= len(accepted) + int(g.get("failedSide") == s)
            )
            totals[arm]["missingDecisionLogs"] += max(0, len(accepted) - len(logs))
            had_empty = False
            for row, frame in zip(logs, accepted):
                assert row["move"] == frame["move"]
                assert abs(row["bank"] - frames[frame["ply"] - 1]["clocks"][i]) < 0.0001
                if row["decisionSource"] == "prefix":
                    continue
                had_empty |= row["decisionSource"] == "empty"
                totals[arm]["decisions"] += 1
                totals[arm]["fallback"] += row["decisionSource"] != "search"
                totals[arm]["source_" + row["decisionSource"]] += 1
                if (
                    row["decisionSource"] == "search"
                    and "iterations" in row
                    and "searchSeconds" in row
                ):
                    iterations[arm].append(row["iterations"])
                    search_seconds[arm].append(row["searchSeconds"])
                if "beliefSeconds" in row:
                    assert row.get("combinedBelief", False) == (arm == "new")
                    ts = row["beliefSeconds"]
                    times[arm].append(ts)
                    totals[arm]["over10"] += ts > 10
            empty_by_arm[arm] = had_empty
            totals[arm]["gamesWithEmptyFallback"] += had_empty
            banks[arm].append(frames[-1]["clocks"][i])
        score = {
            "1-0": int(spec["color"] == "white"),
            "0-1": int(spec["color"] == "black"),
            "1/2-1/2": 0.5,
        }[g["result"]]
        assert score == audited["points"]
        label = (
            "+".join(arm for arm in ("new", "old") if empty_by_arm[arm]) or "neither"
        )
        exhaustion_scores[label]["games"] += 1
        exhaustion_scores[label]["candidatePoints"] += score
        pairs[spec["seed"]][spec["color"]] = score
        state[spec["seed"]].append(
            (spec["whiteSeed"], spec["blackSeed"], tuple(spec["opening"]))
        )
    assert len(pairs) == len(openings) == 100 and all(
        len(set(v)) == 1 and len(v) == 2 for v in state.values()
    )
    score = sum(sum(v.values()) for v in pairs.values())
    assert score == final["points"]
    stats = {}
    for arm in ("new", "old"):
        stats[arm] = dict(
            totals[arm],
            timed=len(times[arm]),
            totalBeliefSeconds=sum(times[arm]),
            maximumBeliefSeconds=max(times[arm]),
            medianEndBank=median(banks[arm]),
            medianSearchSeconds=median(search_seconds[arm]),
            medianSearchIterations=median(iterations[arm]),
            searchMeasured=len(iterations[arm]),
            gamesEndingBelowTenSeconds=sum(value < 10 for value in banks[arm]),
        )
    out = dict(
        result=final,
        openingPairScores=dict(Counter(str(sum(v.values())) for v in pairs.values())),
        seatTelemetry=stats,
        emptyFallbackGroups=dict(exhaustion_scores),
        protocolSha256=sha256(PLAN.read_bytes()).hexdigest(),
    )
    save(ROOT / "results/local-v7-exact-belief-200-audit-2026-11-23.json", out)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
