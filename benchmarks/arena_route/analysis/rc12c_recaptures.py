"""Count observed recaptures in the ordinary-clock RC12 settings versus v10 panel."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys


def square(uci):
    return ord(uci[0]) - ord("a") + 8 * (int(uci[1]) - 1)


def material(board, color):
    value = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9}
    white = sum(value.get(piece.lower(), 0) * (1 if piece.isupper() else -1)
                for piece in board)
    return white if color == "white" else -white


def audit(directory):
    rows = [json.loads(line) for line in (directory / "field/verified.jsonl").read_text().splitlines()]
    rows = [r for r in rows if r["panel"] == "v10-rc19" and r["arm"] == "R12stock"]
    expected = {(p, c) for p in range(100) for c in ("white", "black")}
    assert len(rows) == 200 and {(r["pair"], r["color"]) for r in rows} == expected
    counts = {c: Counter() for c in ("white", "black")}
    cases = []
    for row in sorted(rows, key=lambda r: (r["pair"], r["color"])):
        color = row["color"]
        path = directory / "field/v10-rc19/games" / f"R12stock-{row['pair']:03}-{color}.json.gz"
        zipped = path.read_bytes()
        raw = gzip.decompress(zipped)
        assert row["replaySHA256"] in {hashlib.sha256(b).hexdigest() for b in (zipped, raw)}
        game = json.loads(raw)
        assert game[color] == "R12stock" and game["result"] == row["result"]
        frames = game["frames"]
        tally = counts[color]
        tally["games"] += 1
        seen = False
        for p in range(0 if color == "white" else 1, len(frames)-2, 2):
            before, moved, reply = frames[p:p+3]
            target = square(moved["move"][2:4])
            victim = before["board"][target]
            if victim.lower() not in "pnbrq" or victim.isupper() == (color == "white"):
                continue
            tally["ordinaryCapturesWithReply"] += 1
            if square(reply["move"][2:4]) != target:
                continue
            if p+3 >= len(frames):
                tally["recapturesWithoutNextOwnMove"] += 1
                continue
            delta = material(frames[p+3]["board"], color) - material(before["board"], color)
            if delta > -2:
                continue
            source = square(reply["move"][:2])
            if before[color][source] != "?":
                tally["visibleRecapturesStillDown2"] += 1
                continue
            tally["hiddenRecapturesStillDown2"] += 1
            if not seen:
                cases.append(dict(pair=row["pair"], color=color, turn=p//2+1, move=moved["move"],
                                  recapture=reply["move"], delta=delta, gamePoints=row["points"]))
                tally["gamesWithEvent"] += 1
                tally["winsWithEvent"] += row["points"] == 1
                tally["drawsWithEvent"] += row["points"] == .5
                tally["lossesWithEvent"] += row["points"] == 0
                seen = True
    return dict(study=directory.name, panel="R12stock vs v10", counts=counts, firstEvents=cases)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
