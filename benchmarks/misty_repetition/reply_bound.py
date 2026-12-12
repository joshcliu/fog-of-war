"""Passive two-ply terminal bounds from certified private exact history.

No bot imports this module. A bound of zero means an opponent can force a known
draw on its next reply; it does not mean that drawing is always a bad decision.
Uncertified positions produce no bounds. Deadline cancellation is atomic.
"""
from collections import Counter
import time

from referee import fow_moves, outcome, position_key


def terminal(board, counts, side):
    # This experiment addresses repetition, not halfmove-clock certification.
    # Retain the official royal/repetition/no-moves priority, disabling only 50m.
    copy = board.copy(stack=False)
    copy.halfmove_clock = 0
    result = outcome(copy, counts)
    if result is None:
        return None
    score = 0.0 if result[0] == '1/2-1/2' else (1.0 if (result[0] == '1-0') == side else -1.0)
    return dict(value=score, reason=result[1])


def bound(history, *, deadline):
    start = time.monotonic()
    if history.current is None or history.committed is not None:
        return dict(completed=True, applicable=False, actions={}, transitions=0,
                    seconds=time.monotonic()-start)
    actions = {}; transitions = 0

    def check():
        if time.monotonic() >= deadline:
            raise TimeoutError

    try:
        check()
        board = history.current
        if terminal(board, history.counts, history.side) is not None:
            raise ValueError('Certified current endpoint is already terminal')
        for move in fow_moves(board):
            check()
            post = board.copy(stack=False); post.push(move); transitions += 1
            counts = Counter(history.counts); counts[position_key(post)] += 1
            direct = terminal(post, counts, history.side)
            if direct is not None:
                actions[move.uci()] = dict(upperBound=direct['value'], terminal=direct,
                                          reply=None, exactOwnTerminal=True)
                continue
            worst = 1.0; proof = None
            for reply in fow_moves(post):
                check()
                end = post.copy(stack=False); end.push(reply); transitions += 1
                next_counts = Counter(counts); next_counts[position_key(end)] += 1
                value = terminal(end, next_counts, history.side)
                if value is not None and value['value'] < worst:
                    worst = value['value']
                    proof = dict(upperBound=worst, terminal=value, reply=reply.uci(),
                                 exactOwnTerminal=False)
            if proof is not None:
                actions[move.uci()] = proof
        check()
    except TimeoutError:
        return dict(completed=False, applicable=True, actions={}, transitions=transitions,
                    seconds=time.monotonic()-start)
    return dict(completed=True, applicable=True, actions=actions, transitions=transitions,
                seconds=time.monotonic()-start)
