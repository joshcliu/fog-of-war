"""Grade completed, matched, sealed v10 games on first lasting material loss."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import random
from statistics import fmean


CATEGORIES = ("hiddenQuietLanding", "hiddenCaptureLanding", "hiddenOtherPiece", "visibleTaker", "none")
COLORS = ("white", "black")
VALUE = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9}
STUDIES = {
    "rc12c-white-belief-confirmation-20261201-v1": ("white", "v11-rc16-white"),
    "rc18-quiet-frontier-20261202-v1": ("candidate", "v11-rc18"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def square(uci):
    return 8 * (int(uci[1]) - 1) + ord(uci[0]) - ord("a")


def margin(board, white):
    net = sum(v * (board.count(p.upper()) - board.count(p)) for p, v in VALUE.items())
    return net if white else -net


def require(condition, message):
    if not condition:
        raise ValueError(message)


def first_event(frames, color):
    white = color == "white"
    # Terminal moves with no subsequent own reply cannot satisfy the prespecified window.
    for index in range(int(not white), len(frames)-3, 2):
        before, moved, reply, after = frames[index:index+4]
        victim_square = square(reply["move"][2:4])
        victim = moved["board"][victim_square]
        if victim.lower() not in "nbrq" or victim.isupper() != white:
            continue
        start = margin(before["board"], white)
        if start - margin(after["board"], white) < 3:
            continue
        taker_square = square(reply["move"][:2])
        taker = moved["board"][taker_square]
        require(taker.isalpha() and taker.isupper() != white, "Invalid capture origin")
        seen = before[color][taker_square]
        require(seen == "?" or seen == taker, "Capturer visibility mismatch")
        own = moved["move"]
        if seen != "?":
            kind = "visibleTaker"
        elif square(own[2:4]) != victim_square or before["board"][square(own[:2])].lower() not in "nbrq":
            # Includes a newly promoted piece, since its preceding move was a pawn move.
            kind = "hiddenOtherPiece"
        elif before["board"][victim_square] == "-":
            kind = "hiddenQuietLanding"
        else:
            kind = "hiddenCaptureLanding"
        return kind, start
    return "none", None


def case_row(root, row, expected):
    arm, pair, color = row["arm"], row["pair"], row["color"]
    other = "black" if color == "white" else "white"
    stem = f"{arm}-{pair:03}-{color}"
    compressed = (root / row["panel"] / "games" / (stem + ".json.gz")).read_bytes()
    require(row["replaySHA256"] == sha(compressed), (stem, "sealed replay SHA-256"))
    game = json.loads(gzip.decompress(compressed))
    require(game[color] == arm and game[other] == "v10-rc19", (stem, "seat identity"))
    points = {"1-0": int(color == "white"), "0-1": int(color == "black"), "1/2-1/2": 0.5}[game["result"]]
    require((row["result"], row["reason"], row["points"]) == (game["result"], game["reason"], points),
            (stem, "outcome"))
    require(not row["infra"] and row["failedSide"] is None and game.get("failedSide") is None,
            (stem, "forfeit or worker failure"))
    require(game["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}, (stem, "clock"))
    for seat, checkpoint, seed in ((color, expected, row["candidateSeed"]), (other, "v10-rc19", row["opponentSeed"])):
        receipt = json.loads(game["privateDiagnostics"][seat].splitlines()[0])
        require((receipt["checkpoint"], receipt["seed"]) == ("fogitos-" + checkpoint, seed), (stem, "package/seed"))
    frames = game["frames"]
    require(len(frames) == row["plies"] + 1, (stem, "replay length"))
    for i, frame in enumerate(frames):
        require(frame["ply"] == i and all(len(frame[key]) == 64 for key in ("board", *COLORS)), (stem, "bad frame"))
        if i:
            move = frame["move"]
            require(len(move) in (4, 5) and all(s[0] in "abcdefgh" and s[1] in "12345678"
                    for s in (move[:2], move[2:4])), (stem, "invalid UCI"))
    kind, starting = first_event(frames, color)
    return {"arm": arm, "pair": pair, "color": color, "points": points, "kind": kind,
            "close": starting is not None and abs(starting) <= 2}


def effect(values):
    rng = random.Random(187301)
    samples = sorted(sum(rng.choices(values, k=len(values)))/len(values) for _ in range(5000))
    return {"difference": fmean(values), "ci95": [samples[124], samples[4874]]}


def summarize(cases, arms, pairs):
    rows = {(r["arm"], r["pair"], r["color"]): r for r in cases}
    expected = {(a, p, c) for a in arms for p in range(pairs) for c in COLORS}
    require(len(rows) == len(cases) and set(rows) == expected, "Unbalanced or duplicated matched slots")
    out = {}
    for category in (*CATEGORIES, "anyLoss"):
        def selected(r):
            return r["kind"] != "none" if category == "anyLoss" else r["kind"] == category

        entry = {}
        for arm in arms:
            group = [r for r in cases if r["arm"] == arm and selected(r)]
            entry[arm] = {"games": len(group), "points": sum(r["points"] for r in group),
                         "closeBefore": sum(r["close"] for r in group),
                         "byColor": {c: sum(r["color"] == c for r in group) for c in COLORS}}
        for key, quantity in (("incidenceDelta", lambda r: int(selected(r))),
                              ("closeIncidenceDelta", lambda r: int(selected(r) and r["close"])),
                              ("pointsContributionDelta", lambda r: r["points"] if selected(r) else 0)):
            values = [sum(quantity(rows[arms[0],p,c]) - quantity(rows[arms[1],p,c]) for c in COLORS)/2
                      for p in range(pairs)]
            entry[key] = effect(values)
        out[category] = entry
    for arm in arms:
        require(sum(out[c][arm]["games"] for c in CATEGORIES) == 2*pairs, "category total")
        require(sum(out[c][arm]["points"] for c in CATEGORIES) == sum(r["points"] for r in cases if r["arm"] == arm),
                "point total")
    return out


def audit(study):
    run = study if study.name in STUDIES else study.parent
    challenger, checkpoint = STUDIES[run.name]
    decision = json.loads((study / "decision.json").read_text())
    protocol = json.loads((run / "protocol.json").read_text())
    spec = protocol["panels" if study==run else study.name]["v10-rc19"]
    root = study/"field"
    ledger = (root/"verified.jsonl").read_bytes()
    cases = []
    source = set()
    for line in ledger.splitlines():
        row = json.loads(line)
        require(row["panel"] == "v10-rc19" and row["arm"] in (challenger, "stock"), "wrong comparison")
        require(row["candidateSeed"] == spec["firstSeed"] + row["pair"] and
                row["opponentSeed"] == row["candidateSeed"] + protocol["opponentSeedOffset"], "wrong streams")
        require(row["replaySHA256"] not in source, "duplicate sealed replay")
        source.add(row["replaySHA256"])
        cases.append(case_row(root, row, checkpoint if row["arm"] == challenger else "v11-rc12c"))
    scores = {a: sum(r["points"] for r in cases if r["arm"]==a) for a in (challenger,"stock")}
    official = decision["scores"] if study==run else decision["v10-rc19"]["scores"]
    require(all(scores[a] == official[a]["points"] for a in scores), "official score mismatch")
    return {"study": run.name, "stage": "historical" if study==run else study.name, "challenger": challenger,
            "pairs": spec["pairs"], "ledgerSHA256": sha(ledger), "sealedReplays": len(source), "scores": scores,
            "firstLoss": summarize(cases, (challenger,"stock"), spec["pairs"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path, help="Completed RC16 run directory or RC18 screen/confirmation directory")
    print(json.dumps(audit(parser.parse_args().study)))
