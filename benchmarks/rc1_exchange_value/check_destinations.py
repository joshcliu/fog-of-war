"""Check sealed destination predictions on indistinguishable boards and regrade sampled menus."""
from collections import Counter
from math import exp, isclose, log
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.rc1_exchange_value import destinations as dst
from benchmarks.rc1_exchange_value.trades import material
from benchmarks.submission_composition.study import read, save, sha
import chess
import referee

GRADE = ROOT / "results/local-rc1-hidden-destinations-2026-11-19-v1-score-v3"


def successors(board, history, allowed):
    for move in referee.fow_moves(board):
        if allowed(move):
            child = board.copy(stack=False)
            child.push(move)
            counts = history.copy()
            counts[referee.position_key(child)] += 1
            yield move, child, counts, referee.outcome(child, counts)


def takers(initial, reps, view, frames, ply, entry):
    actor = initial.turn
    actor_loss = "0-1" if actor else "1-0"
    move, board, counts, result = next(successors(initial, reps, lambda m: m == entry))
    if result:
        return []
    square = move.to_square
    # A stationary source survived the preceding opponent move on the same square.
    def can_take(m):
        before = frames[ply-1]["board"][m.from_square]
        return (m.to_square == square and view[m.from_square] == "?" and
                before == frames[ply]["board"][m.from_square] and board.is_capture(m))
    value = (1 if actor else -1) * material(board)
    valid = []
    for taking, child, c, end in successors(board, counts, can_take):
        if end:
            success = end[0] == actor_loss
        else:
            def held(position):
                return value - (1 if actor else -1) * material(position) >= 3
            success = held(child)
            for _, again, _, terminal in successors(child,c,lambda m: m.to_square == square and child.is_capture(m)):
                success &= (terminal[0] == actor_loss if terminal else held(again))
        if success:
            valid.append(taking.uci())
    return sorted(valid)


def run():
    forecasts = {r["game"]:(r, {x["ply"]:x for x in rows}) for r, rows in read(dst.OUT / "forecasts.json")}
    labels = read(GRADE / "labels.json")
    weights = read(dst.OUT / "model.json")["weights"]
    checked = []
    for panel in ("opponent","rc1","test"):
        for case in ("actualDanger","mixed","plain"):
            group = [r for r in labels if r["panel"] == panel and
                     (r[case] if case != "plain" else not r["mixed"])]
            for item in sorted(group, key=lambda x: dst.order("regrade",x["game"],x["ply"]))[:3]:
                game, ply = item["game"], item["ply"]
                if (game,ply) in checked:
                    continue
                record, rows = forecasts[game]
                path = ROOT / record["path"]
                assert sha(path) == record["digest"]
                frames = dst.get(path)["frames"]
                board = referee.FowBoard()
                rep = Counter({referee.position_key(board):1})
                for f in frames[1:ply+1]:
                    board.push_uci(f["move"])
                    rep[referee.position_key(board)] += 1
                row = rows[ply]
                actor = board.turn
                view = frames[ply][item["side"]]
                assert view == referee.observation(board,actor)
                choices = [board.parse_uci(a) for a in row["choices"]]
                origin = choices[0].from_square
                sites = [m.to_square for m in choices]
                x = dst.features(view,actor,origin,sites)
                # Deliberately remove a never-visible enemy piece and verify the view and menu anew.
                edited = False
                for sq, piece in board.piece_map().items():
                    if view[sq] != "?" or piece.color == actor or piece.piece_type == chess.KING:
                        continue
                    alt = board.copy(stack=False)
                    alt.remove_piece_at(sq)
                    alternate_view = referee.observation(alt,actor)
                    menu = sorted(m.uci() for m in referee.fow_moves(alt) if m.from_square == origin and not alt.is_capture(m))
                    if alternate_view == view and menu == row["choices"]:
                        assert dst.features(alternate_view,actor,origin,sites) == x
                        edited = True
                        break
                assert edited
                outcomes = [takers(board,rep,view,frames,ply,m) for m in choices]
                actual = row["choices"].index(frames[ply+1]["move"])
                assert item["takers"] == outcomes[actual]
                for name, coef in weights.items():
                    raw = [exp(sum(a*b for a,b in zip(v,coef))) for v in x]
                    prob = [v/sum(raw) for v in raw]
                    assert all(isclose(a,b,abs_tol=1e-12) for a,b in zip(prob,row[name],strict=True))
                    risk = sum(p for p, hazards in zip(prob,outcomes,strict=True) if hazards)
                    calculated = [-log(prob[actual]), (risk-bool(outcomes[actual]))**2, risk]
                    assert all(isclose(a,b,abs_tol=1e-12) for a,b in zip(calculated,item["label"][name],strict=True))
                checked.append((game,ply))
    save(GRADE / "independent-checks.json",dict(checked=checked, seedSelection="hash within panel and outcome",labels=sha(GRADE / "labels.json")))
    print("Verified", len(checked), "menus with identical private views on distinct boards.")

if __name__ == "__main__":
    run()
