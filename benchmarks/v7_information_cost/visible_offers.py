"""Measure how real opponents respond when a previously hidden piece appears."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import mean

from benchmarks.v7_information_cost import hidden_backing as archive
from benchmarks.public_policy.private_stream import export_actor

chess = archive.chess
memory = archive.memory
ROOT = archive.ROOT
DESIGN = Path(__file__).with_name("visible-offers-protocol.json")
PLAN = json.loads(DESIGN.read_bytes())
OUT = ROOT / "results" / PLAN["id"]


def opportunities(game, roles):
    frames = game["frames"]
    views = {seat: {row["features"]["ply"]: row["features"] for row in export_actor(game, seat)}
             for seat in roles}
    board = archive.FowBoard()
    for ply, (previous, current) in enumerate(zip(frames, frames[1:]), 1):
        move = board.parse_uci(current["move"])
        target = board.piece_type_at(move.from_square)
        quiet = not board.is_capture(move) and not board.is_castling(move) and not move.promotion
        board.push(move)
        seat = "white" if board.turn else "black"
        if seat not in roles or ply + 1 >= len(frames) or not quiet:
            continue
        if target not in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            continue
        features = views[seat][ply]
        view = features["view"]
        square = move.to_square
        victim = view[square].lower()
        if previous[seat][move.from_square] != "?" or victim in ("?", "-"):
            continue
        assert victim == chess.piece_symbol(target)
        captures = [chess.Move.from_uci(token) for token in features["legal"] if token[2:4] == chess.square_name(square)]
        official = [m for m in archive.fow_moves(board) if m.to_square == square and board.is_capture(m)]
        assert set(captures) == set(official)
        costs = [archive.VALUES[chess.PIECE_SYMBOLS.index(view[m.from_square].lower())] for m in captures
                 if view[m.from_square].lower() != "k"]
        if not costs:
            continue
        category = "cheaper" if archive.VALUES[target] - min(costs) >= 3 else "other"
        reply = frames[ply + 1]["move"]
        yield dict(game=game["id"], ply=ply, responder=seat, panel=roles[seat], arrival=move.uci(),
                   piece=victim, leastAttackerCost=min(costs), category=category, reply=reply,
                   takesArrival=chess.Move.from_uci(reply) in captures)


def summarize(rows):
    first = {}
    for row in rows:
        first.setdefault((row["game"], row["responder"], row["category"]), row)
    groups = defaultdict(dict)
    cells = {}
    for cat in ("cheaper", "other"):
        chosen = [row for row in first.values() if row["category"] == cat]
        cells[cat] = dict(taken=sum(r["takesArrival"] for r in chosen), opportunities=len(chosen))
        for row in chosen:
            groups[row["game"]][cat] = int(row["takesArrival"])
    diffs = [g["cheaper"] - g["other"] for g in groups.values() if len(g) == 2]
    rng = Random(2695335101)
    interval = None
    if diffs:
        samples = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(3000))
        interval = [samples[74], samples[2924]]
    return dict(cells=cells, allEvents=len(rows), pairedGames=len(diffs),
                pairedDifference=mean(diffs) if diffs else None, pairedInterval=interval)


def main():
    with archive.compute_slot(PLAN["id"]):
        OUT.mkdir()
        memory.save(OUT / "protocol.json", PLAN)
        rows = []
        counts = Counter()
        sources = {}
        for ref in json.loads(memory.CACHE.read_bytes())["games"]:
            path = ROOT / ref["path"]
            game = memory.decode(path)
            greek = "white" if game["white"] == "Greek Gift" else "black"
            if game[greek + "Version"] != 33:
                continue
            assert game["id"] == ref["id"] and game[greek] == "Greek Gift"
            digest = sha256(path.read_bytes()).hexdigest()
            assert digest == ref["sha256"]
            sources[game["id"]] = digest
            counts["public"] += 1
            rows.extend(opportunities(game, {s: "Greek Gift" if s == greek else "arena opponents"
                                             for s in ("white", "black")}))
        for spec in json.loads((memory.FIELD / "match-roster.json").read_bytes()):
            if spec["arm"] != "off":
                continue
            path = memory.FIELD / "match" / spec["id"] / "replay.json.gz"
            game = memory.decode(path)
            assert game["id"] == spec["id"]
            sources[game["id"]] = sha256(path.read_bytes()).hexdigest()
            counts["Linux v7"] += 1
            rows.extend(opportunities(game, {spec["color"]: "Linux v7"}))
        assert counts == {"public": 102, "Linux v7": 144} and sum(counts.values()) == len(sources)
        memory.save(OUT / "sources.json", sources)
        memory.save(OUT / "events.json", rows)
        panels = {p: summarize([r for r in rows if r["panel"] == p])
                  for p in ("Greek Gift", "arena opponents", "Linux v7")}
        result = dict(games=counts, panels=panels, protocol=sha256(DESIGN.read_bytes()).hexdigest(),
                      runner=sha256(Path(__file__).read_bytes()).hexdigest(),
                      events=sha256((OUT / "events.json").read_bytes()).hexdigest())
        memory.save(OUT / "result.json", result)
        print(panels)


if __name__ == "__main__":
    main()
