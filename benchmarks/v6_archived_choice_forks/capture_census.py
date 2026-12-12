"""Count early queen recaptures with a cheaper alternative in independent v6 games."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import chess
import referee


def material(board, color):
    values = (1, 3, 3, 5, 9)
    return sum(value * (len(board.pieces(piece, color)) - len(board.pieces(piece, not color)))
               for piece, value in enumerate(values, 1))


def capture_options(view, previous_view, color):
    """Sources can see any occupied square they can capture in fog chess."""
    visible = chess.Board(None)
    for square, symbol in enumerate(view):
        if symbol not in "-?":
            visible.set_piece_at(square, chess.Piece.from_symbol(symbol))
    targets = {}
    for target, symbol in enumerate(view):
        before = previous_view[target]
        if symbol in "-?" or before in "-?" or before.isupper() != color:
            continue
        if symbol.isupper() == color or symbol.lower() == "k":
            continue
        attackers = visible.attackers(color, target)
        sources = {source: visible.piece_at(source).piece_type for source in attackers
                   if all(view[s] == "-" for s in chess.SquareSet(chess.between(source, target)))}
        if chess.QUEEN in sources.values() and any(piece < chess.QUEEN for piece in sources.values()):
            targets[target] = sources
    return targets


def scan(path):
    with gzip.open(path, "rt") as stream:
        game = json.load(stream)
    frames = game["frames"]
    board = referee.FowBoard()
    seen = set()
    rows = []
    for ply in range(1, min(30, len(frames) - 1) + 1):
        color = board.turn
        side = "white" if color else "black"
        move = chess.Move.from_uci(frames[ply]["move"])
        if color not in seen and ply >= 5:
            available = capture_options(frames[ply - 1][side], frames[ply - 2][side], color)
            if available:
                assert len(available) == 1
                target, sources = next(iter(available.items()))
                for source in sources:
                    assert any(m.from_square == source and m.to_square == target for m in referee.fow_moves(board))
                kind = sources.get(move.from_square) if move.to_square == target else None
                if kind == chess.QUEEN:
                    kind = "queen"
                elif kind and kind < chess.QUEEN:
                    kind = "cheaper"
                else:
                    kind = "other"
                recaptured = ply + 1 < len(frames) and chess.Move.from_uci(frames[ply + 1]["move"]).to_square == target
                replying_piece = None
                if recaptured and kind != "other":
                    reply = chess.Move.from_uci(frames[ply + 1]["move"])
                    replying_piece = board.piece_at(reply.from_square).symbol().lower()
                swing = None
                if ply + 5 < len(frames):
                    after = board.copy(stack=False)
                    for frame in frames[ply:ply + 6]:
                        after.push_uci(frame["move"])
                    swing = material(after, color) - material(board, color)
                rows.append(dict(game=path.parent.name,cohort=path.parents[2].name,ply=ply,side=side,
                                 choice=kind,move=move.uci(),targetPiece=board.piece_at(target).symbol().lower(),
                                 sixPlyMaterialChange=swing,replyingPiece=replying_piece,
                                 retaken=recaptured if kind != "other" else None))
                seen.add(color)
        board.push(move)
    return rows


def main():
    # The six training cohorts in the leaf study exclude the discovery game.
    cohorts = ("entry-chance", "common-action", "king-horizon", "opponent-response", "opportunity-spread", "survival-exchange")
    rows = []
    for cohort in cohorts:
        games = sorted((ROOT / f"results/sketch5-v6-{cohort}-2026-11-21-v1/match").glob("control-*/replay.json.gz"))
        assert len(games) == 50
        for path in games:
            rows.extend(scan(path))
    return dict(games=300, eligible=len(rows), gamesWithEvent=len({(r["game"], r["cohort"]) for r in rows}),
                choices=dict(Counter(r["choice"] for r in rows)),
                immediatelyRetaken=dict(Counter(r["choice"] for r in rows if r["retaken"])), cases=rows)


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
