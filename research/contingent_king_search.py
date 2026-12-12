"""Enumerate private plans that end in a win within four plies on a finite set of worlds."""
from collections import Counter
from dataclasses import dataclass

from referee import fow_moves, observation, outcome, position_key
from benchmarks.early_trap.attack_survey import label


@dataclass
class Witness:
    terminal_ply: int
    # Each entry maps a feasible shared move to its slowest win in this observation class.
    moves: dict


def merge_options(groups, view, options):
    if view not in groups:
        groups[view] = options.copy()
    else:
        previous = groups[view]
        groups[view] = {a: max(previous[a], options[a]) for a in previous.keys() & options.keys()}


def child(board, action, ledger):
    after = board.copy(stack=False)
    after.push(action)
    counts = ledger.copy()
    counts[position_key(after)] += 1
    return after, counts


def winning_options(board, ledger, oracle):
    result = {}
    for action, verdict in oracle.get(board.fen(promoted=True, en_passant="fen")).items():
        if verdict != "W" or label(board, action, ledger) != "W":
            continue
        after, counts = child(board, board.parse_uci(action), ledger)
        result[action] = 3 if outcome(after, counts) else 4
    return result


def search_world(board, action, ledger, oracle):
    """None also rules out the perfect-information relaxation on this world."""
    side = board.turn
    win = "1-0" if side else "0-1"
    after, counts = child(board, board.parse_uci(action), ledger)
    end = outcome(after, counts)
    if end:
        return Witness(1, {}) if end[0] == win else None
    seen = observation(after, side)
    witness = Witness(0, {})
    for reply in fow_moves(after):
        current, repetitions = child(after, reply, counts)
        end = outcome(current, repetitions)
        if end:
            if end[0] != win:
                return None
            witness.terminal_ply = 2
            continue
        options = winning_options(current, repetitions, oracle)
        if not options:
            return None
        merge_options(witness.moves, (seen, observation(current, side)), options)
    return witness


def shared_plan(witnesses):
    groups = {}
    horizon = 0
    for witness in witnesses:
        if witness is None:
            return None
        horizon = max(horizon, witness.terminal_ply)
        for view, options in witness.moves.items():
            merge_options(groups, view, options)
            if not groups[view]:
                return None
    policy = {}
    for view, options in groups.items():
        action = min(options, key=lambda a: (options[a], a))
        policy[view] = action
        horizon = max(horizon, options[action])
    return horizon, policy


def verify(board, first, policy, ledger):
    """Check a sealed policy using all legal replies and only the competition referee."""
    side = board.turn
    win = "1-0" if side else "0-1"
    after, counts = child(board, board.parse_uci(first), ledger)
    end = outcome(after, counts)
    if end:
        return "win" if end[0] == win else "nonwin"
    seen = observation(after, side)
    for reply in fow_moves(after):
        now, reps = child(after, reply, counts)
        end = outcome(now, reps)
        if end and end[0] == win:
            continue
        if end:
            return "nonwin"
        action = policy.get((seen, observation(now, side)))
        if action is None:
            return "uncovered"
        if action not in {m.uci() for m in fow_moves(now)} or label(now, action, reps) != "W":
            return "nonwin"
    return "win"


def root_search(boards, menu, oracle):
    ledgers = [Counter({position_key(b): 1}) for b in boards]
    if not boards or any({m.uci() for m in fow_moves(b)} != set(menu) for b in boards):
        raise ValueError("Root positions disagree about the legal menu")
    single, shared, informed = {}, {}, []
    for action in sorted(menu):
        witnesses = []
        for i, (board, ledger) in enumerate(zip(boards, ledgers, strict=True)):
            witness = search_world(board, action, ledger, oracle)
            if witness is None:
                break
            witnesses.append(witness)
            if i == 0:
                one = shared_plan(witnesses)
                if one is not None:
                    single[action] = one
        if len(witnesses) == len(boards):
            informed.append(action)
            plan = shared_plan(witnesses)
            if plan is not None:
                shared[action] = plan
    return single, shared, informed
