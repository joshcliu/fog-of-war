"""Audit matched Black opening choices against the frozen protocol and the recorded games."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v8_black_defense.review_board_rule_forks import read


POINTS = {"1-0": 0, "1/2-1/2": .5, "0-1": 1}


def audit(directory):
    root = Path(__file__).resolve().parents[2]
    sealed = root / "benchmarks/plans" / (directory.name + ".json")
    assert sealed.read_bytes() == (directory / "protocol.json").read_bytes()
    plan = read(sealed)
    seeds = [s["seed"] for s in plan["origins"]]
    closed = [json.loads(line) for line in (directory / "forks-closed.jsonl").read_text().splitlines()]
    assert len(set(seeds)) == len(seeds) == len(closed) and all(r["ok"] for r in closed)
    rows = sorted((r["row"] for r in closed), key=lambda r:r["index"])
    assert [r["index"] for r in rows] == list(range(len(seeds)))
    result = read(directory / "result.json")
    points = Counter()
    native = Counter()
    deltas = defaultdict(list)
    primary = []
    forfeits = []
    terminals = 0
    dispositions = Counter()
    for row in rows:
        i = row["index"]
        folder = directory / "forks" / str(i)
        assert read(folder / "receipt.json") == row
        dispositions[row["status"]] += 1
        if row["status"] == "other private history":
            assert row["own"] != plan["previousOwnMove"] or row["privateViews"] != plan["privateViews"]
            continue
        if row["status"] != "forked":
            if row.get("outcome", {}).get("failedSide"):
                forfeits.append([i, "pre", row["outcome"]["failedSide"]])
            continue
        choice = read(folder / "choice.json")
        arms = read(folder / "arms.json")
        frames = read(folder / "prefix.json.gz")["frames"]
        actual = row["native"]
        native[actual] += 1
        assert actual == choice["native"]
        assert [f["black"] for f in frames] == choice["privateViews"] == plan["privateViews"]
        assert frames[2]["move"] == choice["previousOwnMove"] == plan["previousOwnMove"]
        order = sorted(set(plan["alternatives"]) | {actual})
        random.Random(seeds[i]).shuffle(order)
        assert order == choice["order"] and set(arms) == set(order)
        first = arms[order[0]]
        for move, arm in arms.items():
            replay = read(folder / (move + ".json.gz"))
            assert replay["frames"][:4] == frames and replay["frames"][4]["move"] == move
            assert replay["outcome"] == row["outcomes"][move] == arm["outcome"]
            assert arm["postDecisionClocks"] == replay["frames"][4]["clocks"] == first["postDecisionClocks"]
            assert all(abs(x-y) < 1e-5 for x,y in zip(choice["postDecisionClocks"], arm["postDecisionClocks"], strict=True))
            assert arm["probes"] == first["probes"]
            assert [(s["seq"], s["workers"]) for s in arm["snapshot"]] == [(s["seq"], s["workers"]) for s in first["snapshot"]]
            audit_frames(dict(frames=replay["frames"], **replay["outcome"]), 800)
            if replay["outcome"].get("failedSide"):
                forfeits.append([i, move, replay["outcome"]["failedSide"]])
            terminals += 1
        scores = {k:POINTS[v["outcome"]["result"]] for k,v in arms.items()}
        points["native"] += scores[actual]
        for move in plan["alternatives"]:
            points[move] += scores[move]
            deltas[move].append(scores[move]-scores[actual])
        primary.append(scores["d5c4"]-scores["e7e6"])
    assert terminals == result["terminalBranches"] and dict(native) == result["nativeChoices"]
    assert dict(dispositions) == result["dispositions"] and dict(points) == result["points"]
    assert sorted(forfeits) == sorted(result["forfeits"])
    for differences, comp in [(primary, result["primaryCaptureMinusE6"])] + [
        (vals, result["versusNativeAdjusted"][move]) for move,vals in deltas.items()
    ]:
        if differences:
            assert abs(sum(differences)/len(differences)-comp["gain"]) < 1e-12
            assert sum(x>0 for x in differences) == comp["improved"]
            assert sum(x<0 for x in differences) == comp["worsened"]
            assert differences.count(0) == comp["same"]
    return dict(verifiedOrigins=len(rows), verifiedTerminalBranches=terminals, result=result)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
