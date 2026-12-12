"""Independent move, observation and leaf checks against the course referee."""
from collections import Counter
import chess
from referee import FowBoard, observation, outcome, fow_moves
from benchmarks.scouting_value.policy import Branch, evaluate, fit

WEIGHTS = (0, 1, 3, 3, 5, 9, 0)
MASK = (1 << 64) - 1


def priority(seed, move):
    code = (move.from_square * 64 + move.to_square) * 8 + ((move.promotion - 1) + 1 if move.promotion else 0)
    x = ((seed ^ code) + 0x9e3779b97f4a7c15) & MASK
    x = ((x ^ (x >> 30)) * 0xbf58476d1ce4e5b9) & MASK
    x = ((x ^ (x >> 27)) * 0x94d049bb133111eb) & MASK
    return x ^ (x >> 31)


def score(board, actor, at_leaf=False):
    result = outcome(board, Counter())
    if result:
        if result[0] == "1/2-1/2":
            return 0
        return 32 if (result[0] == "1-0") == actor else -32
    if at_leaf:
        material = sum(WEIGHTS[piece] * (len(board.pieces(piece,actor)) - len(board.pieces(piece,not actor)))
                       for piece in range(1, 6))
        return max(-16, min(16, material))
    return None


def check_branch(oracle, fen, action, seed, capture):
    b = FowBoard(fen)
    actor = b.turn
    branch = oracle.branch(fen, action, seed, capture)
    b.push_uci(action)
    assert branch.view == observation(b, actor)
    if score(b, actor) is not None:
        assert branch.reply == "-" and branch.terminal == score(b, actor)
        return 0
    def order(move):
        worth = 1 if b.is_en_passant(move) else WEIGHTS[b.piece_type_at(move.to_square) or 0]
        return (worth if capture else 0, priority(seed, move))
    answer = max(fow_moves(b), key=order)
    assert answer.uci() == branch.reply
    b.push(answer)
    assert branch.terminal == score(b, actor)
    if branch.terminal is not None:
        return 0
    expected = {}
    for m in fow_moves(b):
        b.push(m)
        v = score(b, actor)
        if v is None:
            scores = []
            for reply in fow_moves(b):
                b.push(reply)
                scores.append(score(b, actor, True))
                b.pop()
            v = min(scores)
        expected[m.uci()] = v
        b.pop()
    assert expected == branch.values
    return len(expected)


def qualify(oracle):
    cases = [(chess.STARTING_FEN, "e2e4"),
             ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 20", "e5d6"),
             ("k7/4P3/8/8/8/8/7p/4K3 w - - 0 20", "e7e8n"),
             ("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 20", "e1c1"),
             ("4k3/8/8/8/8/8/8/R3K2R w KQ - 99 60", "e1g1")]
    total = sum(check_branch(oracle, fen, action, seed, capture)
                for fen, action in cases for seed, capture in [(993124499, True), (993124500, False)])
    # Disjoint observations can justify different actions. Identical observations cannot.
    def node(view, a, b):
        return [Branch(view, "response", None, {"a": a, "b": b})]
    distinct = [node("left", 9, 0), node("left", 9, 0), node("right", 0, 9), node("right", 0, 9)]
    plan = fit(distinct)
    assert evaluate(plan, distinct)["informed"] == 9 and evaluate(plan, distinct)["blind"] == 4.5
    same = [node("same", 9, 0), node("same", 0, 9)]
    assert evaluate(fit(same), same)["changes"] == 0
    assert evaluate(plan,[node("unseen", 0, 9)])["changes"] == 0
    only_b = [[Branch("left", "response", None, {"b": 5})]]
    assert evaluate(plan, only_b)["informed"] == evaluate(plan, only_b)["blind"] == 5
    return {"refereeWorlds": len(cases), "tables": 2*len(cases), "followups": total, "policyFixtures": 4}
