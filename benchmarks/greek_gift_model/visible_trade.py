"""Compare decisions to offer a visible equal trade in the same private position."""
import json
from pathlib import Path
import random

from benchmarks.greek_gift_model.material_opportunities import material
from benchmarks.greek_gift_model.prepare_defense import hash_file
from benchmarks.greek_gift_model.qualify_opening import DATA, OUT, ROOT, compute_slot, read, save
from benchmarks.public_policy.private_stream import export_actor
from referee import FowBoard, fow_moves
import chess

DESIGN = Path(__file__).with_name("visible_trade_protocol.json")
VALUES = dict(p=1, n=3, b=3, r=5, q=9, k=0)


def band(difference):
    return "ahead" if difference >= 3 else "behind" if difference <= -3 else "level"


def options(f):
    view, white = f["view"], f["side"] == "white"
    board = chess.BaseBoard(None)
    opaque = 0
    for i, c in enumerate(view):
        if c == "?":
            opaque |= chess.BB_SQUARES[i]
        elif c != "-":
            board.set_piece_at(i, chess.Piece.from_symbol(c))
    trades, quiet = [], False
    for uci in f["legal"]:
        move = chess.Move.from_uci(uci)
        src, dst = move.from_square, move.to_square
        own, victim = view[src].lower(), view[dst].lower()
        assert victim != "?"
        if victim == "-":
            ep = own == "p" and dst == f["ep"] and src % 8 != dst % 8
            quiet |= not ep and not move.promotion
            continue
        if own in "pk" or victim in "pk" or VALUES[own] != VALUES[victim]:
            continue
        occupied = (board.occupied | opaque) & ~chess.BB_SQUARES[src]
        if board.attackers_mask(not white, dst, occupied):
            trades.append(uci)
    return trades if quiet else []


def inspect(game, side, folder):
    white = side == "white"
    folder = folder / "histories" / game["id"]
    native = [json.loads(s) for s in (folder / "native.jsonl").read_text().splitlines()]
    accepted = read(folder / "accepted.json")
    private = export_actor(game, side)
    assert len(accepted) == len(native) == len(private)
    referee = FowBoard()
    captured = 0
    rows = []
    for ply, frame in enumerate(game["frames"][:-1]):
        actual = game["frames"][ply + 1]["move"]
        if referee.turn == white:
            index = ply // 2
            f = private[index]["features"]
            m = native[index]["move"]
            assert private[index]["target"] == actual and f["ply"] == ply and accepted[index]["move"] == m
            assert m in f["legal"] and abs(native[index]["bank"] - f["clock"]) < .0002
            own = sum(VALUES[c.lower()] for c in f["view"] if c.isalpha() and c.isupper() == white)
            diff = own - (39 - captured)
            truth = material(referee) * (1 if white else -1)
            trades = options(f) if index >= 6 else []
            if trades:
                # Check each privately identified defender can really capture back.
                for uci in trades:
                    move = chess.Move.from_uci(uci)
                    referee.push(move)
                    assert any(reply.to_square == move.to_square for reply in fow_moves(referee))
                    referee.pop()
                rows.append(dict(ply=ply, band=band(diff), trueBand=band(truth), moves=trades,
                                 historical=actual, native=m, source=native[index]["decisionSource"]))
            action = chess.Move.from_uci(actual)
            src, dst = action.from_square, action.to_square
            victim = f["view"][dst]
            if victim.isalpha():
                assert victim.isupper() != white
                captured += VALUES[victim.lower()]
            elif f["view"][src].lower() == "p" and dst == f["ep"] and src % 8 != dst % 8:
                captured += 1
        referee.push_uci(actual)
    return dict(id=game["id"], side=side, turns=len(native), rows=rows)


def summarize(games):
    bands = ("ahead", "behind", "level")
    def counts(rows, b):
        eligible = [r for r in rows if r["band"] == b]
        return [len(eligible), sum(r["historical"] in r["moves"] for r in eligible),
                sum(r["native"] in r["moves"] for r in eligible)]
    strata = {side: [[counts(g["rows"], b) for b in bands] for g in games if g["side"] == side]
              for side in ("white", "black")}
    assert all(len(rows) == 40 for rows in strata.values())
    def contrast(sample):
        diffs = []
        for i in (0, 1):
            n, teacher, v7 = map(sum, zip(*(r[i] for r in sample)))
            if not n:
                return None
            diffs.append((teacher - v7) / n)
        return diffs[0] - diffs[1]
    all_rows = [r for g in games for r in g["rows"]]
    cells = {}
    for b in bands:
        n, h, v = counts(all_rows, b)
        cells[b] = dict(opportunities=n, historical=h, v7=v,
                        sameMaterialBracket=sum(r["band"] == r["trueBand"] == b for r in all_rows),
                        games=sum(any(r["band"] == b for r in g["rows"]) for g in games))
    rng = random.Random(2472423001)
    draws = [contrast(rng.choices(strata["white"], k=40) + rng.choices(strata["black"], k=40))
             for _ in range(4000)]
    valid = sorted(x for x in draws if x is not None)
    interval = [valid[99], valid[3899]] if len(valid) == 4000 else None
    effect = contrast(strata["white"] + strata["black"])
    exposure = all(cells[b]["opportunities"] >= 40 and cells[b]["games"] >= 12 for b in bands[:2])
    return dict(cells=cells, effect=effect, interval=interval, validResamples=len(valid), exposure=exposure)


def main():
    refs = read(OUT / "v30-hidden-checks.json")["games"]
    assert len(refs) == len({r["id"] for r in refs}) == 80
    panel_paths = read(DESIGN.with_name("private_scouting_protocol.json"))["panels"]
    results = {}
    for panel, path in panel_paths.items():
        folder = ROOT / path
        assert read(folder / "result.json")["complete"]
        games = []
        for ref in refs:
            file = DATA / "replays" / (ref["id"] + ".json")
            assert hash_file(file) == ref["sha256"]
            game = read(file)
            side = ref["side"] if panel == "Greek Gift v30" else ("black" if ref["side"] == "white" else "white")
            games.append(inspect(game, side, folder))
        results[panel] = summarize(games)
        save(OUT / ("visible-trades-" + ("greek" if panel == "Greek Gift v30" else "field") + ".json"), games)
    greek = results["Greek Gift v30"]
    field = next(r for label, r in results.items() if label != "Greek Gift v30")
    passed = (greek["exposure"] and field["exposure"] and greek["effect"] >= .1 and
              greek["interval"] is not None and greek["interval"][0] > 0 and field["effect"] > 0)
    save(OUT / "visible-trades.json", dict(protocol=hash_file(DESIGN), panels=results, advance=passed))
    print(json.dumps(dict(panels=results, advance=passed), indent=2))


if __name__ == "__main__":
    with compute_slot("Measure visible exchange choices in matched private histories"):
        main()
