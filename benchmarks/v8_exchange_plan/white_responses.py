"""Describe what each responder could see, was able to do, and actually played."""
from collections import Counter
import json
from pathlib import Path

from benchmarks.v8_black_defense.tempo_audit import chess, read_games, referee


def describe(board, capture, response, responder_view, native):
    responder = board.turn
    target = capture.to_square
    can_take = sorted(move.uci() for move in referee.fow_moves(board) if move.to_square == target)
    recapture = response.to_square == target
    other_capture = board.is_capture(response) and not recapture
    king = board.king(not responder)
    prior_attack = board.is_attacked_by(responder, king)
    after = board.copy(stack=False)
    after.push(response)
    new_threat = after.is_attacked_by(responder, king) and not prior_attack
    visible = responder_view[target] != "?"
    weights = native.get("strategy", {})
    return dict(move=response.uci(), recaptured=recapture, visibleToResponder=visible,
                recaptureOptions=can_take, otherCapture=other_capture, newKingAttack=new_threat,
                nativePolicyOnChosen=weights.get(response.uci()),
                nativeMassOnRecapture=sum(weights.get(move,0.) for move in can_take) if weights else None)


def frequencies(rows):
    c = Counter()
    for row in rows:
        took = row["recaptured"]
        legal = bool(row["recaptureOptions"])
        assert not legal or row["visibleToResponder"]
        assert not took or row["move"] in row["recaptureOptions"]
        c["decisions"] += 1
        c["recaptured"] += took
        c["couldRecapture"] += legal
        c["declinedAvailable"] += legal and not took
        c["noAvailableRecapture"] += not legal
        c["otherCaptures"] += row["otherCapture"]
        c["newKingAttack"] += row["newKingAttack"]
        c["quietMove"] += not took and not row["otherCapture"]
        if not took:
            c["visibleWithoutRecapture"] += row["visibleToResponder"]
    return dict(c)


def archive(directory):
    by_responder = {"white":[], "black":[]}
    for i, game in read_games(directory):
        board = referee.FowBoard()
        frames = game["frames"]
        enrolled = set()
        for ply, row in enumerate(game["trace"]):
            m = chess.Move.from_uci(row["move"])
            side = "white" if board.turn else "black"
            responder = "black" if board.turn else "white"
            view = frames[ply][side]
            pieces = "NBRQ" if board.turn else "nbrq"
            first = (responder not in enrolled and view[m.from_square] in pieces
                     and view[m.to_square] in pieces.swapcase())
            board.push(m)
            if first:
                enrolled.add(responder)
                if ply+1<len(game["trace"]):
                    next_row=game["trace"][ply+1]
                    response=chess.Move.from_uci(next_row["move"])
                    data=describe(board,m,response,frames[ply+1][responder],next_row)
                    by_responder[responder].append(dict(origin=i, capture=m.uci(), ply=ply, **data))
    return dict(counts={side:frequencies(rows) for side,rows in by_responder.items()},rows=by_responder)


if __name__=="__main__":
    import sys
    print(json.dumps(archive(Path(sys.argv[1])), indent=2))
