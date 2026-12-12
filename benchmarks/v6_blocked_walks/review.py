"""Audit sealed diagnostic receipts and the turn preceding the two largest stalls."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import referee


def terminal_after(board, move, history):
    child = board.copy(stack=False)
    child.push(move)
    counts = history.copy()
    counts[referee.position_key(child)] += 1
    return child, counts, referee.outcome(child, counts)


def forcing_reply(board, history, focal):
    """Find an opponent reply that wins immediately or after every legal defense."""
    winner = "1-0" if not focal else "0-1"
    for reply in referee.fow_moves(board):
        position, counts, result = terminal_after(board, reply, history)
        if result:
            if result[0] == winner:
                return reply.uci()
            continue
        for defense in referee.fow_moves(position):
            _, _, result = terminal_after(position, defense, counts)
            if not result or result[0] != winner:
                break
        else:
            return reply.uci()
    return None


def earlier_position(case, turns_before=1):
    folder = ROOT / case["folder"]
    with gzip.open(folder / "replay.json.gz", "rt") as stream:
        frames = json.load(stream)["frames"]
    prior_ply = 2 * (case["turn"] - 1 - turns_before) + int(case["side"] == "black")
    board = referee.FowBoard()
    history = Counter([referee.position_key(board)])
    for frame in frames[1:prior_ply+1]:
        board.push_uci(frame["move"])
        history[referee.position_key(board)] += 1
    actual = frames[prior_ply+1]["move"]
    actual_reply = frames[prior_ply+2]["move"]
    alternatives = []
    witnesses = {}
    winner = "1-0" if not board.turn else "0-1"
    for move in referee.fow_moves(board):
        child, counts, result = terminal_after(board, move, history)
        witness = None
        if result:
            if result[0] == winner:
                witness = "immediately capturable"
        else:
            witness = forcing_reply(child, counts, board.turn)
        if witness:
            witnesses[move.uci()] = witness
        else:
            alternatives.append(move.uci())
    return dict(game=folder.name, ownTurn=case["turn"]-turns_before, side=case["side"],
                actual=actual, actualReply=actual_reply, forcingReply=witnesses.get(actual),
                legalMoves=len(witnesses)+len(alternatives), escapesWithinHorizon=alternatives,
                trueBoard=board.fen(), privateView=frames[prior_ply][case["side"]])


def review(output):
    plan = json.loads((output / "protocol.json").read_bytes())
    gate = json.loads((output / "gate.json").read_bytes())
    rows = gate["rows"]
    rates = []
    useful = 0
    for case, row in zip(plan["cases"], rows, strict=True):
        paths = [output / f"case-{row['case']:02}" / (name + ".json") for name in ("measure", "redirect")]
        left, right = (json.loads(p.read_bytes()) for p in paths)
        assert left["prefix"] == right["prefix"] and left["seq"] == right["seq"] == case["turn"]
        base, test = left["row"], right["row"]
        assert base["positions"] == test["positions"] and base["walkAttempts"] == row["baseWalks"]
        for receipt in (base, test):
            assert sum(receipt[key] for key in ("walkPublished", "walkTerminal", "walkFresh", "walkBusy", "walkRace")) == receipt["walkAttempts"]
        if case["stress"]:
            rates.append(test["iterations"] / base["iterations"])
            useful += int(row["survivingMoves"] >= 2 and test["walkRedirected"] > 0)
    assert useful == gate["usefulStress"] and median(rates) == gate["medianIterationsRatio"]
    rank = sorted((r for r in rows if r["stress"]), key=lambda r: -r["baseWalks"])
    windows = []
    for row in rank[:2]:
        case = plan["cases"][row["case"]]
        window = []
        for distance in range(1, min(case["turn"], 7)):
            example = earlier_position(case, distance)
            window.append(example)
            if example["escapesWithinHorizon"]:
                break
        windows.append(window)
    return dict(sha256=hashlib.sha256((output / "gate.json").read_bytes()).hexdigest(),
                checkedDecisions=len(rows)*2, useful=useful, iterationRatio=median(rates),
                earlier=windows)


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2))
