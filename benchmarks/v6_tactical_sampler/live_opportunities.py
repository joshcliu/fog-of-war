"""Grade where fresh-board sampling could affect an immediate loss in actual play."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "vendor/mit-starter"))
import referee


def category(row):
    if row is None:
        return "missingTrace"
    if row["decisionSource"] != "search":
        return "otherDecisionSource"
    if row.get("samplerExpired"):
        return "expired"
    if row["tacticalSwaps"]:
        return "swapped"
    if row["sampleCandidates"]:
        return "scoredWithoutSwap"
    if row["freshWorlds"]:
        return "freshWithoutScoring"
    return "carriedOnly" if row["carriedWorlds"] else "noSearchRoots"


def exposure(board, choice, side):
    # King capturability has first priority in referee.outcome.
    # No nonterminal player to move can already take the opposing king.
    assert not board.is_attacked_by(side, board.king(not side))
    moves = referee.fow_moves(board)
    losses = 0
    chosen_loss = False
    for move in moves:
        board.push(move)
        try:
            loses = board.is_attacked_by(not side, board.king(side))
            losses += loses
            if move == choice:
                chosen_loss = loses
        finally:
            board.pop()
    return losses, len(moves), chosen_loss


def scan(directory):
    plan = json.loads((directory / "protocol.json").read_bytes())
    result = {}
    for arm in plan["arms"]:
        counts = defaultdict(Counter)
        games = []
        for path in sorted((directory / "match").glob(arm + "-*")):
            spec = json.loads((path / "spec.json").read_bytes())
            with gzip.open(path / "replay.json.gz", "rt") as stream:
                replay = json.load(stream)
            tracefile = path / (spec["color"] + ".jsonl.gz")
            rows = {}
            if tracefile.exists():
                with gzip.open(tracefile, "rt") as stream:
                    rows = {r["decision"]: r for r in map(json.loads, stream)}
            focal = spec["color"] == "white"
            board = referee.FowBoard()
            graded_loss = False
            swaps = []
            for frame in replay["frames"][1:]:
                ply = board.ply()
                choice = board.parse_uci(frame["move"])
                if board.turn == focal:
                    row = rows.get(ply // 2 + 1)
                    assert row is None or row["move"] == choice.uci()
                    label = category(row)
                    losses, legal, selected = exposure(board, choice, focal)
                    assert not selected or frame["ply"] == len(replay["frames"]) - 1
                    graded_loss |= selected
                    bucket = counts[label]
                    bucket["turns"] += 1
                    bucket["noImmediateLosingMove"] += losses == 0
                    bucket["canChooseToAvoidLoss"] += 0 < losses < legal
                    bucket["allMovesLoseImmediately"] += losses == legal
                    bucket["playedAvoidableLoss"] += selected and losses < legal
                    if label == "swapped":
                        swaps.append(dict(ply=ply, move=choice.uci(), legal=legal,
                                          losing=losses, choseLoss=selected))
                board.push(choice)
            expected_loss = (replay["reason"] == "King capturable" and
                             replay["result"] == ("0-1" if focal else "1-0"))
            assert graded_loss == expected_loss, path
            games.append(dict(id=spec["id"], swapDecisions=swaps))
        assert len(games) == 2 * plan["pairs"]
        result[arm] = dict(bySource=counts, games=games)
    return result


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    result = scan(directory)
    with (directory / "live-threat-opportunities.json").open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({arm: value["bySource"] for arm, value in result.items()}))
