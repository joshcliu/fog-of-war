"""Review both sides' last private decisions in the frozen population replay panel."""
import gzip
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import chess
import referee
from benchmarks.obscuro_transfer.study import audit_frames


def read(path):
    return json.loads(path.read_text())


def measure(folder):
    spec = read(folder / "spec.json")
    receipt = read(folder / "receipt.json")
    seat = ["white", "black"].index(spec["color"])
    cmd = receipt["commands"][seat]
    assert receipt["clock"] == [180, 2] and receipt["roles"][seat] == "reserve"
    assert cmd[cmd.index("--brain")+1].endswith("/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain")
    assert cmd[cmd.index("--role")+1] == "candidate" and cmd[cmd.index("--rounds")+1] == "0"
    path = folder / "replay.json.gz"
    with gzip.open(path, "rt") as f:
        game = json.load(f)
    audit_frames(game, 800)
    row = dict(id=spec["id"], opponent=spec["opponent"], color=spec["color"],
               points=read(folder/"score.json")["points"], reason=game["reason"],
               replaySha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if row["reason"] != "King capturable":
        return row
    frames = game["frames"]
    board = referee.FowBoard()
    for frame in frames[1:-1]:
        board.push(board.parse_uci(frame["move"]))
    loser = board.turn
    defender = "white" if loser else "black"
    attacker = "black" if loser else "white"
    move = board.parse_uci(frames[-1]["move"])
    view = frames[-2][defender]
    king_move = board.piece_type_at(move.from_square) == chess.KING
    evasions = []
    for action in referee.fow_moves(board):
        board.push(action)
        if not board.is_attacked_by(board.turn, board.king(loser)):
            evasions.append(action.uci())
        board.pop()
    board.push(move)
    squares = list(board.attackers(not loser, board.king(loser)))
    assert squares
    # The loser's move can remove attackers but cannot move an enemy piece.
    assert all(board.piece_at(sq).symbol() == frames[-2]["board"][sq] for sq in squares)
    seen = [chess.square_name(sq) for sq in squares if view[sq] != "?"]
    enemy_king = "K" if loser else "k"
    row.update(defender=defender, lastMove=move.uci(), ply=frames[-1]["ply"],
               movedKing=king_move, attackers=[chess.square_name(sq) for sq in squares],
               attackersSeen=seen, winnerSawKingAtPreviousDecision=(
                   enemy_king in frames[-3][attacker] if len(frames)>=3 else None),
               hindsightEvasions=evasions)
    if defender == spec["color"]:
        with gzip.open(folder/(defender+".jsonl.gz"), "rt") as f:
            trace = [json.loads(line) for line in f if line.strip()]
        seat_moves = [f["move"] for f in frames[seat+1::2]]
        assert [v["move"] for v in trace] == seat_moves[:len(trace)]
        if len(trace) < len(seat_moves):
            row.update(decisionSource="missing final trace", boards=None)
            return row
        last = trace[-1]
        assert last["decision"] == len(seat_moves) and last["move"] == move.uci()
        row.update(decisionSource=last["decisionSource"], boards=last.get("positions"),
                   bank=last["bank"], probability=last.get("strategy",{}).get(move.uci())
                   if isinstance(last.get("strategy"),dict) else None)
    return row


def main(plan):
    dest = ROOT/plan["output"]
    if dest.exists():
        raise FileExistsError(dest)
    rows = [measure(p) for p in sorted((ROOT/plan["input"]).glob("*-reserve"))]
    assert Counter(r["opponent"] for r in rows) == {"adaptive":24, "arena-v4":24, "auxiliary":24}
    tables = {}
    for side, points in (("wins",1),("losses",0)):
        selected = [r for r in rows if r["points"]==points and r["reason"]=="King capturable"]
        tables[side] = dict(games=len(selected), allAttackersHidden=sum(not r["attackersSeen"] for r in selected),
            winnerSawKing=sum(r["winnerSawKingAtPreviousDecision"] is True for r in selected),
            winnerViewAvailable=sum(r["winnerSawKingAtPreviousDecision"] is not None for r in selected),
            movedKing=sum(r["movedKing"] for r in selected),
            evasionExisted=sum(bool(r["hindsightEvasions"]) for r in selected))
    with dest.open("x") as f:
        json.dump(dict(tables=tables,games=rows), f, indent=2)
    print(json.dumps(tables))


if __name__ == "__main__":
    main(read(Path(sys.argv[1])))
