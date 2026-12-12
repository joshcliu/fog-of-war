"""Count quiet landings lost to unseen captures in sealed, verified replays."""
import gzip
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


def first_loss(frames, color, material, square):
    for index in range(int(color == "black"), len(frames) - 3, 2):
        before, moved, reply, after = frames[index:index + 4]
        source = square(moved["move"][:2])
        target = square(moved["move"][2:4])
        taker = square(reply["move"][:2])
        piece = before["board"][source]
        if piece.lower() not in "nbrq" or before["board"][target] != "-":
            continue
        if square(reply["move"][2:4]) != target or before[color][taker] != "?":
            continue
        assert piece.isupper() == (color == "white") and moved["board"][target] == piece
        balance = material(before["board"], color)
        loss = balance - material(after["board"], color)
        if loss >= 3:
            return dict(turn=index // 2 + 1, move=moved["move"], reply=reply["move"],
                        piece=piece, startingBalance=balance, netLoss=loss)
    return None


def audit(stage):
    runs = stage.parent.parent
    sys.path.insert(0, str(runs / "rc12c-overnight-belief-20261201-v1"))
    from archived_recaptures import material, square
    ledger = (stage / "field/verified.jsonl").read_bytes()
    rows = [json.loads(line) for line in ledger.splitlines()]
    counts = {}
    cases = []
    seen = set()
    for row in rows:
        arm, pair, color = row["arm"], row["pair"], row["color"]
        key = (arm, pair, color)
        assert key not in seen
        seen.add(key)
        summary = counts.setdefault(arm, Counter())
        summary["games"] += 1
        path = stage / "field" / row["panel"] / "games" / f"{arm}-{pair:03}-{color}.json.gz"
        data = path.read_bytes()
        raw = gzip.decompress(data)
        assert row["replaySHA256"] in {hashlib.sha256(x).hexdigest() for x in (raw, data)}
        replay = json.loads(raw)
        assert replay[color] == arm and replay["result"] == row["result"] and row["failedSide"] is None
        event = first_loss(replay["frames"], color, material, square)
        if event:
            summary["gamesWithLoss"] += 1
            summary["nonwinsWithLoss"] += row["points"] < 1
            summary["outrightLossesWithLoss"] += row["points"] == 0
            summary["nonwinsWithinTwoBeforeLoss"] += row["points"] < 1 and abs(event["startingBalance"]) <= 2
            cases.append(dict(arm=arm, pair=pair, color=color, gamePoints=row["points"], **event))
    return dict(ledgerSHA256=hashlib.sha256(ledger).hexdigest(), counts=counts, firstEvents=cases)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]))))
