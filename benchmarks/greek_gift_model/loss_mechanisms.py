"""Compare how Greek Gift and its opponents lost their kings in the public archive."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import DATA, OUT, compute_slot, read, save
from referee import FowBoard, fow_moves, observation
import chess


def classify(game, side):
    frames = game["frames"]
    board = FowBoard()
    for frame in frames[1:-1]:
        board.push(board.parse_uci(frame["move"]))
    defender = board.turn
    assert defender == (side == "white") and len(frames) >= 2
    before, final = frames[-2:]
    view = before[side]
    assert observation(board, defender) == view
    king = board.king(defender)
    prior_attack = board.is_attacked_by(not defender, king)
    committed = board.parse_uci(final["move"])
    moving_king = board.piece_type_at(committed.from_square) == chess.KING
    capture = board.is_capture(committed)
    legal = fow_moves(board)
    safe = []
    for move in legal:
        board.push(move)
        if not board.is_attacked_by(board.turn, board.king(defender)):
            safe.append(move.uci())
        board.pop()
    assert committed in legal and committed.uci() not in safe
    board.push(committed)
    attackers = list(board.attackers(board.turn, board.king(defender)))
    assert attackers and observation(board, defender) == final[side]
    if not safe:
        kind = "forced"
    elif prior_attack:
        kind = "missedEscape"
    elif moving_king:
        kind = "kingEnteredAttack"
    else:
        assert all(board.piece_type_at(sq) in (chess.ROOK, chess.QUEEN, chess.BISHOP) for sq in attackers)
        kind = "openedLineToOwnKing"
    return dict(id=game["id"], side=side, defender=game[side], version=game[side+"Version"], opponent=game["black" if defender else "white"],
                reason=game["reason"], kind=kind, ply=before["ply"], move=committed.uci(), previousMove=before["move"],
                wasAttacked=prior_attack, kingMoved=moving_king, capture=capture,
                sameView=len(frames)>=3 and frames[-3][side]==view, survivingActions=len(safe), legalActions=len(legal),
                attackers=[dict(square=chess.square_name(sq), piece=board.piece_at(sq).symbol(), previouslyVisible=view[sq]!="?") for sq in attackers])


def audit():
    manifest = read(DATA/"manifest.json")
    listing = {r["id"]:r for r in read(DATA/"selection.json")}
    groups = defaultdict(Counter)
    rows = []
    for entry in manifest["games"]:
        game = listing[entry["id"]]
        side = "white" if game["white"] == "Greek Gift" else "black"
        version = game[side+"Version"]
        if version == 33:
            continue
        assert version in (25,27,28,29,30)
        phase = "development" if version == 30 else "training"
        groups[phase]["games"] += 1
        if game["result"] == "1/2-1/2":
            groups[phase]["draws"] += 1
            continue
        losing = "white" if game["result"] == "0-1" else "black"
        counts = groups[phase + ("GreekLost" if side == losing else "FieldLost")]
        counts["losses"] += 1
        if game["reason"] != "King capturable":
            counts["otherTermination"] += 1
            continue
        data = (ROOT/entry["path"]).read_bytes()
        assert sha256(data).hexdigest() == entry["sha256"]
        event = classify(json.loads(data), losing)
        event["greekVersion"] = version
        counts[event["kind"]] += 1
        rows.append(event)
    result = dict(groups=groups, rows=rows, source=sha256((DATA/"manifest.json").read_bytes()).hexdigest(),
                  interpretation="Terminal positions conditional on an actual loss by the indicated team. Referee boards audit actual moves and legal escapes. These frequencies do not measure how often a proposed Fogitos attack wins.")
    save(OUT/"greek-terminal-losses.json", result)
    print(dict(groups), flush=True)


if __name__ == "__main__":
    with compute_slot("Compare terminal losses by Greek Gift and its opponents before v33"):
        audit()
