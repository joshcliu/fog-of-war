"""Describe ordinary v7 trajectories from the completed 192-origin defense study."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"vendor/mit-starter"))
import chess
import referee
from benchmarks.arena_v7_material.analyze import board_value


def material(board, side):
    return sum(value*(len(board.pieces(kind, side))-len(board.pieces(kind, not side)))
               for kind, value in enumerate((0, 1, 3, 3, 5, 9)) if kind)


def read_games(directory):
    for index in range(192):
        folder = directory/"forks"/str(index)
        receipt = json.loads((folder/"receipt.json").read_bytes())
        tag = "native" if receipt["enrolled"] else "unforked"
        with gzip.open(folder/(tag+".json.gz")) as f:
            yield index, json.load(f)


def analyze(directory):
    totals = {color:Counter() for color in ("white", "black")}
    positions = {color:Counter() for color in totals}
    records = []
    for index, game in read_games(directory):
        frames, outcome = game["frames"], game["outcome"]
        white_result = {"1-0":1., "1/2-1/2":.5, "0-1":0.}[outcome["result"]]
        board = referee.FowBoard()
        before_moves = {"white":[], "black":[]}
        for i, frame in enumerate(frames[:-1]):
            m = chess.Move.from_uci(frames[i+1]["move"])
            side = board.turn
            color = "white" if side else "black"
            score = white_result if side else 1.-white_result
            assert frame[color] == referee.observation(board, side)
            # Both seats get a separate decision at the same full-move number.
            balance = material(board, side)
            before_moves[color].append(balance)
            if board.fullmove_number in (8, 12, 16, 20):
                band = "down3" if balance <= -3 else "up3" if balance >= 3 else "within2"
                key = f"move{board.fullmove_number}_{band}"
                positions[color][key+"_games"] += 1
                positions[color][key+"_points"] += score
                if max(before_moves[color][-2:]) <= -3:
                    key = f"move{board.fullmove_number}_persistent_down3"
                    positions[color][key+"_games"] += 1
                    positions[color][key+"_points"] += score
            last = i == len(frames)-2 and outcome["reason"] == "King capturable"
            movers_king = board.king(side)
            if last:
                assert score == 0
                previously_attacked = bool(board.attackers(not side, movers_king))
                moving_king = m.from_square == movers_king
            board.push(m)
            if last:
                attackers = board.attackers(not side, board.king(side))
                assert attackers
                visible = any(frame[color][sq] != "?" for sq in attackers)
                key = ("already_attacked_" if previously_attacked else "new_attack_") + ("king_move" if moving_king else "other_move")
                c = totals[color]
                c["terminal_king_losses"] += 1
                c[key] += 1
                c["attacker_visible_before"] += visible
                c["within_two_or_ahead_before"] += balance >= -2
                c["down_three_or_more_before"] += balance <= -3
                c["down_three_at_last_two_own_turns"] += len(before_moves[color]) >= 2 and max(before_moves[color][-2:]) <= -3
                row = game["trace"][-1]
                source = row.get("decisionSource", "forced fork move")
                c["source_"+source] += 1
                records.append(dict(index=index, seat=color, ply=i, move=m.uci(), material=balance,
                                    source=source, mechanism=key, visible=visible,
                                    attackers=[chess.square_name(sq) for sq in attackers]))
    return dict(origins=192, terminal=totals, landmarks=positions, decisions=records)


def exchange_followthrough():
    results = ROOT/"results"
    base = results/"sketch5-v7-material-forks-2026-11-22-v1/forks"
    reviewed = json.loads((results/"sketch5-v7-material-low-clock-2026-11-22-v1/replay-audit.json").read_bytes())
    rows = []
    for case in reviewed["examples"]:
        branches = case["detail"]
        if case["side"] != "black" or "safer" not in branches:
            continue
        if not (branches["original"]["balanceAfterFour"] <= -3 < branches["safer"]["balanceAfterFour"]):
            continue
        start = case["move"]*2-1
        with gzip.open(base/case["id"]/"safer.json.gz") as f:
            frames = json.load(f)["frames"]
        balance = [board_value(frame["board"], False) for frame in frames]
        assert balance[start+4] == branches["safer"]["balanceAfterFour"]
        # Consecutive Black decision points that are both before game end.
        first = next((i-start for i in range(start+6, len(frames)-3, 2)
                      if max(balance[i],balance[i+2]) <= -3), None)
        rows.append(dict(id=case["id"], start=start, old=case["historical"], new=case["alternative"],
                         at4=balance[start+4], firstPersistentDeficitAtPliesAfter=first,
                         endPliesAfter=len(frames)-1-start, score=case["scores"]["safer"]))
    assert len(rows) == 7
    return rows


if __name__ == "__main__":
    report = exchange_followthrough() if sys.argv[1:] == ["--exchanges"] else analyze(Path(sys.argv[1]))
    print(json.dumps(report, indent=2))
