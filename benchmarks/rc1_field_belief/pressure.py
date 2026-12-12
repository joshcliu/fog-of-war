"""Count hidden attacks and legal escapes for both players on every actual arena turn."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.rc1_field_belief.prepare import ARCHIVE, LOCAL
from benchmarks.submission_composition.study import read, save, sha


def invisible(attackers, view):
    return bool(attackers) and all(view[sq] == "?" for sq in attackers)


def game_counts(meta):
    path = ROOT / meta["path"]
    assert sha(path) == meta["sha256"]
    game = read(path)
    board = referee.FowBoard()
    counts = {"v5": Counter(), "opponent": Counter()}
    incidents = []
    for frame, after_frame in zip(game["frames"], game["frames"][1:]):
        actor = board.turn
        side = "white" if actor else "black"
        role = "v5" if game[side] == "Fogitos" else "opponent"
        count = counts[role]
        own_king = board.king(actor)
        incoming = board.attackers(not actor, own_king)
        blind = invisible(incoming, frame[side])
        choices = referee.fow_moves(board)
        actual = after_frame["move"]
        safe_count = 0
        hidden_attacks = set()
        outcomes = {}
        for move in choices:
            board.push(move)
            own_king = board.king(actor)
            opposing_king = board.king(not actor)
            assert own_king is not None and opposing_king is not None
            unsafe = board.is_attacked_by(not actor, own_king)
            safe_count += not unsafe
            attacks = board.attackers(actor, opposing_king)
            if not unsafe and attacks:
                if invisible(attacks, referee.observation(board, not actor)):
                    hidden_attacks.add(move.uci())
            outcomes[move.uci()] = unsafe
            board.pop()
        assert actual in outcomes
        loses = outcomes[actual]
        count["moves"] += 1
        count["turnsOfferingHiddenAttack"] += bool(hidden_attacks)
        count["playedHiddenAttack"] += actual in hidden_attacks
        count["incomingAllHidden"] += blind
        count["escapableIncomingAllHidden"] += blind and safe_count > 0
        count["escapedIncomingAllHidden"] += blind and not loses
        count["newlyExposedKing"] += loses and not incoming
        count["failedUnderVisibleAttack"] += loses and bool(incoming) and not blind
        count["failedUnderHiddenAttack"] += loses and blind
        count["forcedLoss"] += safe_count == 0
        count["lossesOnBoard"] += loses
        if loses or blind:
            incidents.append(dict(ply=frame["ply"], role=role, action=actual, hiddenIncoming=blind,
                                  total=len(choices), safe=safe_count, loses=loses))
        board.push(board.parse_uci(actual))
    assert sum(c["lossesOnBoard"] for c in counts.values()) == (meta["reason"] == "King capturable")
    return dict(id=game["id"], rank=meta["rank"], counts=counts, incidents=incidents)


def main():
    rows = [game_counts(g) for g in read(ARCHIVE/"manifest.json")["games"]]
    totals = defaultdict(Counter)
    for row in rows:
        for role, count in row["counts"].items():
            totals[role].update(count)
    save(LOCAL/"pressure.json", dict(games=rows, totals=totals,
         interpretation="All played turns, both seats in the same 50 games. Hidden check requires our move to survive and all attacking pieces to be invisible to the defender in the resulting observation. Oracle opportunity and escape denominators are retrospective. Check threats can end by immediate countercapture."))
    print(dict(totals))


if __name__ == "__main__":
    main()
