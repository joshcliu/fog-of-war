"""Give both referee lanes a single live v7 opponent until their focal moves differ."""
from contextlib import ExitStack
from copy import deepcopy
import random

from benchmarks.v8_reveal_timing import study as base

live = base.live
ARMS = base.ARMS


def seats(focal, opponent, side):
    return [focal, opponent] if side == 0 else [opponent, focal]


def opponent_reply(games, players, opponent_side):
    first, mirror = (games[a] for a in ARMS)
    assert first.seat == mirror.seat == opponent_side
    assert first.frames[-1] == mirror.frames[-1]
    assert first.clocks == mirror.clocks and first.pending == mirror.pending
    assert first.wire_input[opponent_side] == mirror.wire_input[opponent_side]
    # Equivalent to delivering the same incoming views and bank on both wires.
    # Only the real actor is called. Its clock debit also covers the mirror.
    for seat in (0, 1):
        assert live.referee.observation(first.board, seat == 0) == live.referee.observation(mirror.board, seat == 0)
    bank = first.clocks[opponent_side]
    row, failure = live.decide(first, players)
    mirror.pending = deepcopy(first.pending)
    mirror.wire_input[opponent_side] = first.wire_input[opponent_side].copy()
    mirror.clocks[opponent_side] = first.clocks[opponent_side]
    receipt = dict(ply=len(first.trace), bank=bank, paid=bank-first.clocks[opponent_side],
                   move=row["move"] if row else None)
    if failure:
        return failure, receipt
    outcomes = [live.commit(g, row) or live.end(g) for g in (first, mirror)]
    assert outcomes[0] == outcomes[1] and first.frames[-1] == mirror.frames[-1]
    return outcomes[0], receipt


def couple(common, actors, opponent, seed, dest, *, placebo=False, fixed=False):
    side = common.seat
    games = {a: deepcopy(common) for a in ARMS}
    players = {a: seats(actors[a], opponent, side) for a in ARMS}
    assert base.batch.streams(players["before"], seed) == base.batch.streams(players["after"], seed)
    order_rng = random.Random(seed+1)
    recorded = {}
    first_difference = None
    shared = []
    decisions = []
    outcomes = {}
    # An identical-policy control only measures early divergence. No terminal score is assigned.
    for turn in range(1, 402):
        assert all(g.seat == side for g in games.values())
        assert games["before"].clocks == games["after"].clocks
        assert games["before"].frames[-1] == games["after"].frames[-1]
        bank = games["before"].clocks[side]
        order = list(ARMS)
        order_rng.shuffle(order)
        rows = {}
        for arm in order:
            rows[arm], failure = live.decide(games[arm], players[arm])
            if failure:
                outcomes[arm] = failure
        assert games["before"].wire_input[side] == games["after"].wire_input[side]
        duration = {a: bank-games[a].clocks[side] for a in ARMS}
        if not outcomes:
            for g in games.values():
                g.clocks[side] = bank-max(duration.values())
        moves = {a: rows[a]["move"] if rows[a] else None for a in ARMS}
        decisions.append(dict(turn=turn, ply=len(games["before"].trace), bank=bank,
                              seconds=duration, moves=moves))
        for arm in ARMS:
            row = rows[arm]
            if turn == 1:
                recorded[arm] = ({k: row.get(k) for k in ("move", "decisionSource", "carriedWorlds", "rootWorlds",
                                                         "priorReplyMoves", "priorDeepReplyMoves")} if row else None)
            if arm not in outcomes:
                terminal = live.commit(games[arm], row) or live.end(games[arm])
                if terminal:
                    outcomes[arm] = terminal
        if moves["before"] != moves["after"]:
            if all(moves.values()):
                first_difference = decisions[-1]
            break
        if outcomes or ((placebo or fixed) and turn == 3):
            break
        terminal, reply = opponent_reply(games, players["before"], 1-side)
        shared.append(reply)
        if terminal:
            outcomes = {a: terminal for a in ARMS}
            break
    else:
        raise RuntimeError("coupled trajectory exceeded referee horizon")

    # From the first differing action on, give each ongoing game the opponent state
    # just before that difference. Neither copy has observed either new action yet.
    unfinished = [a for a in ARMS if a not in outcomes]
    snapshot = None
    if not placebo:
        with ExitStack() as scope:
            if len(unfinished) == 2 and first_difference:
                if opponent.context is None:
                    base.shared.save(dest/"unavailable-snapshot.json", dict(decisions=decisions, sharedReplies=shared))
                    raise RuntimeError("shared opponent was busy at the split")
                signatures = []
                for arm in unfinished:
                    peer, sig = base.clone(opponent, scope)
                    players[arm] = seats(actors[arm], peer, side)
                    signatures.append(sig)
                assert signatures[0] == signatures[1]
                snapshot = signatures[0]
            order_rng.shuffle(unfinished)
            for arm in unfinished:
                g = games[arm]
                if fixed and not first_difference:
                    result = None
                else:
                    result = live.play(g, players[arm], len(g.trace)+3 if fixed else 800)
                if result is None and not fixed:
                    raise RuntimeError("missing terminal outcome")
                outcomes[arm] = result or dict(result="*", reason="fixed qualification")
    for arm in ARMS:
        g = games[arm]
        outcome = outcomes.get(arm, dict(result="*", reason="identical-policy drift diagnostic"))
        live.log_game(dest, ("placebo-" if placebo else "")+arm, g, outcome)
        if not fixed and not placebo:
            base.forks.audit_frames(dict(frames=g.frames, **outcome), 800)
    detail = dict(sharedReplies=shared, decisions=decisions, firstDifference=first_difference,
                  splitSnapshot=snapshot, outcomes=outcomes, returns=recorded)
    base.shared.save(dest/("placebo.json" if placebo else "coupling.json"), detail)
    return detail

