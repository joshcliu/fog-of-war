"""How often does each player choose an immediate king threat when it has a quiet alternative?"""
from collections import Counter, defaultdict
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import DATA, OUT, compute_slot, read, save
from referee import FowBoard, fow_moves


def review(game, native):
    board = FowBoard()
    counts = {name: Counter() for name in ("greek", "field", "v7OnField")}
    for frame in game["frames"][1:]:
        white = board.turn
        side = "white" if white else "black"
        actual = board.parse_uci(frame["move"])
        actor = "greek" if game[side] == "Greek Gift" else "field"
        choices = {actor: actual.uci()}
        ply = frame["ply"] - 1
        if actor == "field":
            choices["v7OnField"] = native[ply]
        categories = {}
        for move in fow_moves(board):
            board.push(move)
            fatal = board.is_attacked_by(board.turn, board.king(white))
            threat = board.is_attacked_by(white, board.king(board.turn))
            categories[move.uci()] = "fatal" if fatal else "threat" if threat else "quiet"
            board.pop()
        assert all(m in categories for m in choices.values())
        if "quiet" in categories.values() and "threat" in categories.values():
            for name, move in choices.items():
                counts[name]["opportunities"] += 1
                counts[name][categories[move]] += 1
        board.push(actual)
    return counts


def summarize(rows):
    names = ("greek", "field", "v7OnField")
    by_color = [[r for r in rows if r["greekSide"] == color] for color in ("white", "black")]
    assert [len(x) for x in by_color] == [40,40]
    def rates(sample):
        return {name: sum(r[name]["threat"] for r in sample) / sum(r[name]["opportunities"] for r in sample) for name in names}
    main = rates(rows)
    rng = random.Random(307215)
    diffs = defaultdict(list)
    for _ in range(2000):
        sample = rng.choices(by_color[0], k=40) + rng.choices(by_color[1], k=40)
        values = rates(sample)
        for a,b in (("greek","field"),("field","v7OnField")):
            diffs[a+"Minus"+b].append(values[a]-values[b])
    ci = {name: [sorted(vals)[49], sorted(vals)[1949]] for name,vals in diffs.items()}
    return dict(counts={name:sum((r[name] for r in rows), Counter()) for name in names},
                rates=main, intervals=ci, ratesByGreekColor=[rates(s) for s in by_color])


def main():
    source = ROOT/"results/sketch5-v7-greek-private-defense-2026-11-22-v1"
    assert read(source/"result.json")["returned"] == 80
    rows = []
    for g in read(OUT/"v30-hidden-checks.json")["games"]:
        gid = g["id"]
        game = read(DATA/"replays"/(gid+".json"))
        native = {x["ply"]:x["move"] for x in read(source/"histories"/gid/"accepted.json")}
        side = "white" if game["white"] == "Greek Gift" else "black"
        assert game[side+"Version"] == 30
        rows.append(dict(id=gid, greekSide=side, **review(game,native)))
    stats = summarize(rows)
    save(OUT/"forcing-style.json", dict(summary=stats, games=rows,
        definition="An eligible turn has a legal move that threatens immediate king capture and a quiet legal move; both survive immediate capture of the mover's own king. Rates include every eligible turn, including when the player chose a fatal move. All actions were audited with referee truth after play. Greek and field players occupied opposite seats of the same games; field and v7 chose on the same private histories and clocks. Exploratory comparison of real reached positions; the intervals resample whole games within Greek Gift's color."))
    print(stats)


if __name__ == "__main__":
    with compute_slot("Measure forcing play among genuine king-threat opportunities"):
        main()
