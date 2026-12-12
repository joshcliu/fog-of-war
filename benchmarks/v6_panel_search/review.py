"""Verify the finished local panel-search screen against its recorded games."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot

STUDY = ROOT / "results/local-v6-panel-consensus-2026-11-21-v1"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    summary = read(STUDY / "summary.json")
    pins = read(STUDY / "pins.json")
    assert all(digest(ROOT / path) == expected for path, expected in pins.items())
    roster = read(STUDY / "roster.json")
    assert len(set(map(tuple, roster))) == len(roster) == 16
    arms = {}
    histories = {}
    for mode, seed, side in roster:
        counts = arms.setdefault(mode, {"points": 0, "byColor": Counter(), "decisions": 0,
                                  "selectionOnDisagreement": Counter(), "overlap": {}, "timings": []})
        folder = STUDY / f"{mode}-{seed}-{side}"
        score = read(folder / "score.json")
        replay_file = folder / "replay.json.gz"
        assert score["replayHash"] == digest(replay_file)
        replay = json.loads(gzip.decompress(replay_file.read_bytes()))
        assert replay["result"] in {"1-0", "0-1", "1/2-1/2"}
        points = .5 if replay["result"] == "1/2-1/2" else float((side == "white") == (replay["result"] == "1-0"))
        assert points == score["points"] and not replay.get("failedSide") and not score["failed"]
        counts["points"] += points
        counts["byColor"][side] += points
        frames = replay["frames"][1:]
        decisions = {}
        focal = frames[(0 if side == "white" else 1)::2]
        rows = [json.loads(line) for line in (folder / (side + ".jsonl")).read_text().splitlines()]
        assert len(rows) >= len(focal)
        for row, frame in zip(rows, focal):
            ply, move = frame["ply"], frame["move"]
            assert row["move"] == move
            decisions[ply] = {k: row.get(k) for k in ("move", "panelPrimary", "panelSecondary", "positions", "decisionSource")}
            counts["decisions"] += 1
            counts["timings"].append(row["replySeconds"])
            if row.get("panelDisagreed") and row.get("panelComparable"):
                left, right = row["panelPrimary"], row["panelSecondary"]
                selected = "primary" if left == move else "secondary" if right == move else "third"
                counts["selectionOnDisagreement"][selected] += 1
                expected = left if mode == "primary" else row["panelCompromise"]
                assert move == expected
            if "panelOverlap" in row:
                union = row["panelPrimaryDistinct"] + row["panelSecondaryDistinct"] - row["panelOverlap"]
                if union:
                    label = "above256" if row["positions"] > 256 else "atMost256"
                    counts["overlap"].setdefault(label, []).append(row["panelOverlap"] / union)
        histories[mode, seed, side] = ([f["move"] for f in frames], points, decisions)
    for mode, counts in arms.items():
        assert counts["points"] == summary["arms"][mode]["points"]
        counts["medianReplySeconds"] = median(counts.pop("timings"))
        counts["distinctBoardJaccard"] = {k: {"n": len(x), "median": median(x)} for k, x in counts.pop("overlap").items()}
    pairs = []
    for _, seed, side in roster:
        if _ != "consensus":
            continue
        a, pa, da = histories["primary", seed, side]
        b, pb, db = histories["consensus", seed, side]
        ply = next((i for i, (x,y) in enumerate(zip(a,b), 1) if x != y), None)
        pairs.append({"seed": seed, "side": side, "pointsPrimary": pa, "pointsConsensus": pb,
                      "firstDifferentPly": ply, "primaryMove": a[ply-1] if ply else None,
                      "consensusMove": b[ply-1] if ply else None, "primaryDecision": da.get(ply),
                      "consensusDecision": db.get(ply)})
    return {"pinsVerified": len(pins), "arms": arms, "pairedGames": pairs}


if __name__ == "__main__":
    with compute_slot("Audit completed paired panel-search games"):
        report = run()
        with (STUDY / "review.json").open("x") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")

