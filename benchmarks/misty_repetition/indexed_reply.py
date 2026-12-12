"""Private-history repetition certificates, indexed by repeated target position.

Experimental and not imported by a playing bot. Emits only an upper bound of
zero: either the known repetition is reached, or an earlier draw ends the line.
It deliberately does not claim a loss after a potentially earlier 50-move draw.
"""
from collections import defaultdict
import time

import chess
from referee import FowBoard, position_key


def signature(board, side):
    return tuple(board.pieces_mask(role, side) for role in chess.PIECE_TYPES)


def royal_terminal(board):
    king = board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn, king)


def moves_into(board, target):
    """Propose only moves whose changed piece squares can reach target.

    Full Fog position-key equality checks the proposal, including side, cleaned
    castling rights and pseudo-legal EP. The masks also admit promotions and
    castling; no ordinary-chess check restrictions are imposed.
    """
    removed = added = 0
    for role in chess.PIECE_TYPES:
        before = board.pieces_mask(role, board.turn)
        after = target.pieces_mask(role, board.turn)
        removed |= before & ~after
        added |= after & ~before
    if not removed or not added:
        return
    key = position_key(target)
    for move in board.generate_pseudo_legal_moves(from_mask=removed, to_mask=added):
        child = board.copy(stack=False); child.push(move)
        if position_key(child) == key:
            yield move, child


def bound(history, *, deadline, clock=time.monotonic):
    start = clock(); checks = transitions = targets_count = 0
    applicable = history.current is not None and history.committed is None
    actions = {}

    def finish(completed):
        end = clock()
        completed = completed and (not applicable or end < deadline)
        return dict(completed=completed, applicable=applicable,
            actions=actions if completed else {}, transitions=transitions,
            repeatedTargets=targets_count, deadlineChecks=checks, seconds=end-start)

    def check():
        nonlocal checks
        checks += 1
        if clock() >= deadline:
            raise TimeoutError

    if not applicable:
        return finish(True)
    try:
        check()
        board = history.current
        if royal_terminal(board) or history.counts[position_key(board)] >= 3:
            raise ValueError('Certified current position is already terminal')
        keys = {key for key, count in history.counts.items() if count >= 2}
        # Two plies visit each side-to-move at most once. Without two witnessed
        # prior occurrences, no third occurrence can be certified on that path.
        if not keys:
            return finish(True)
        by_key = {}; plies = defaultdict(list)
        for ply, witness in history.witnesses.items():
            check()
            target = FowBoard(witness.fen); key = position_key(target)
            if key in keys:
                by_key[key] = target; plies[key].append(ply)
        if set(by_key) != keys or any(len(plies[k]) != history.counts[k] for k in keys):
            raise ValueError('Occurrence count lacks independent endpoint witnesses')
        targets_count = len(keys)
        replies = defaultdict(list)
        for key, target in by_key.items():
            if target.turn == history.side:
                replies[signature(target, history.side)].append((key, target))
        for move in board.generate_pseudo_legal_moves():
            check(); post = board.copy(stack=False); post.push(move); transitions += 1
            # Official royal termination takes precedence over repetition.
            if royal_terminal(post):
                continue
            own_key = position_key(post)
            if own_key in keys:
                actions[move.uci()] = dict(upperBound=0.0, reply=None,
                    reason='third certified occurrence after own move',
                    witnessPlies=sorted(plies[own_key]), conditionalContinuation=False)
                continue
            # A move into an earlier full position cannot capture a piece:
            # total piece count never increases. Therefore the opponent must
            # leave our pieces fixed. This selects relevant repeated targets.
            for key, target in replies.get(signature(post, history.side), ()):
                check()
                for reply, end in moves_into(post, target):
                    check(); transitions += 1
                    if royal_terminal(end):
                        continue
                    actions[move.uci()] = dict(upperBound=0.0, reply=reply.uci(),
                        reason='opponent can reach third certified occurrence if play continues',
                        witnessPlies=sorted(plies[key]), conditionalContinuation=True)
                    break
                if move.uci() in actions:
                    break
        check()
        return finish(True)
    except TimeoutError:
        return finish(False)
