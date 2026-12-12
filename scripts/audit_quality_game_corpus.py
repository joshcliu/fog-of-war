"""Check every dataset identity, rank and outcome; replay a fixed sample with the course rules."""

from hashlib import sha256
import json
from pathlib import Path
import sys

from build_quality_game_corpus import DEFAULT, PARTS, RESULTS, ended_by_forfeit, records
from sketch5_game_inventory import digest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import referee


def replay(row):
    board = referee.FowBoard()
    frames = row.get("frames")
    for i in range(len(row["moves"]) + 1):
        if frames:
            source = frames[i]
            expected = referee.make_frame(board, source["clocks"])
            assert all(source[s] == expected[s] for s in ("white", "black")), (
                row["key"],
                i,
                "private view",
            )
            if "board" in source:
                assert expected["board"] == source["board"], (
                    row["key"],
                    i,
                    "true board",
                )
            else:
                assert board.board_fen(promoted=True) == source["fen"].split()[0], (
                    row["key"],
                    i,
                    "fen",
                )
        if i < len(row["moves"]):
            move = referee.chess.Move.from_uci(row["moves"][i])
            assert move in referee.fow_moves(board), (row["key"], i, move)
            board.push(move)


def audit(dest):
    manifest = json.loads((dest / "manifest.json").read_bytes())
    registry = json.loads((dest / "lineage.json").read_bytes())
    ranks = {team["id"]: team["rank"] for team in manifest["ranking"]}
    seen = set()
    summary = {}
    for part in PARTS:
        count = plies = forfeits = 0
        review = []
        for r in records(dest / (part + ".jsonl.gz")):
            assert (
                r["key"] == digest(r["moves"])
                and r["key"] not in seen
                and r["result"] in RESULTS
            )
            seen.add(r["key"])
            if part != "other-rl":
                assert len(r["frames"]) == len(r["moves"]) + 1
                for p in r["players"].values():
                    if part.startswith("arena"):
                        assert p["rank"] == ranks[p["teamId"]] and 1 <= p["rank"] <= 30
                        if part == "arena-top30-v4plus":
                            assert p["version"] >= 4
                    else:
                        assert (
                            registry[p["evidenceId"]]["minimumVersion"]
                            == p["releaseLineageAtLeast"]
                            >= 4
                        )
            count += 1
            forfeits += ended_by_forfeit(r)
            plies += len(r["moves"])
            # Lowest hashed game keys give a stable audit panel, independent of result and iteration order.
            if len(review) < 32 or r["key"] < review[-1]["key"]:
                review.append(r)
                review.sort(key=lambda row: row["key"])
                del review[32:]
        assert (count, plies) == (
            manifest["cohorts"][part]["games"],
            manifest["cohorts"][part]["plies"],
        )
        assert forfeits == manifest["cohorts"][part].get("forfeits", 0)
        for row in review:
            replay(row)
        summary[part] = dict(
            checkedGames=count,
            checkedPlies=plies,
            fullyReplayedGames=len(review),
            fullyReplayedPlies=sum(len(r["moves"]) for r in review),
        )
    for name, item in manifest["files"].items():
        assert sha256((dest / name).read_bytes()).hexdigest() == item["sha256"], name
    (dest / "audit.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    audit(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
