"""Offline-only, short royal-attack certificates from a complete private belief.

No bot imports this module. A certificate is conditional on the caller's exact
support provenance. It never upgrades sampled or previously truncated support.
"""
from collections import Counter
import time

import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key


class BudgetExpired(Exception):
    pass


def certify_move(*, roots, private_observation, side, move, snapshot, endpoint,
                 digest, generation, inherited_truncation, dropped_continuations,
                 deadline, max_nodes=50000, max_worlds=32):
    """Check one common irreversible action, then every enemy reply per world.

    Decisions use only private roots/observation and explicit support metadata.
    The final capture must be visible in the resulting private observation.
    A draw, escaping reply, invalid support or budget exit yields no certificate.
    """
    nodes = 0
    completed = []
    roots, snapshot = tuple(roots), dict(snapshot)

    def budget():
        if time.monotonic() >= deadline or nodes >= max_nodes:
            raise BudgetExpired

    def push(board, action):
        nonlocal nodes
        budget()
        child = board.copy(stack=False)
        child.push(action)
        nodes += 1
        return child

    def result(status, reason, **extra):
        return dict(status=status, certified=status == 'proved', move=move,
                    reason=reason, nodes=nodes, completedWorlds=len(completed),
                    worlds=completed, **extra)

    if (not 0 < len(roots) <= max_worlds or len(set(roots)) != len(roots)
            or inherited_truncation or dropped_continuations
            or snapshot.get('coverage') != 'exact'
            or snapshot.get('size') != len(roots)
            or snapshot.get('endpoint') != endpoint
            or snapshot.get('generation') != generation
            or snapshot.get('digest') != digest):
        return result('ineligible', 'requires the entire current exact support')
    if not isinstance(private_observation, str) or len(private_observation) != 64:
        return result('ineligible', 'invalid private observation')
    action = chess.Move.from_uci(move)
    win = '1-0' if side else '0-1'
    try:
        for fen in roots:
            budget()
            board = FowBoard(fen)
            if (board.turn != side or observation(board, side) != private_observation
                    or board.king(side) is None or board.king(not side) is None
                    or action not in fow_moves(board)):
                return result('ineligible', 'inconsistent private root or illegal common action')
            # A one-step win already available is handled by the existing bot.
            # Repetition counts before an irreversible move are deliberately
            # unknown, so no quiet-root claim is allowed here.
            if board.is_attacked_by(side, board.king(not side)):
                return result('ineligible', 'king capture already available')
            if not (board.piece_type_at(action.from_square) == chess.PAWN
                    or board.is_capture(action)):
                return result('ineligible', 'root action is reversible')
            child = push(board, action)
            assert child.halfmove_clock == 0
            # Pawn movement/capture makes every older repetition key unreachable.
            counts = Counter({position_key(child): 1})
            terminal = outcome(child, counts)
            if terminal is not None:
                if terminal[0] != win:
                    return result('refuted', 'root action loses or draws', counterexample=dict(fen=fen, terminal=terminal))
                completed.append(dict(fen=fen, terminal=terminal, replies=[]))
                continue
            replies = []
            for reply in sorted(fow_moves(child), key=lambda item: item.uci()):
                after = push(child, reply)
                after_counts = counts.copy()
                after_counts[position_key(after)] += 1
                terminal = outcome(after, after_counts)
                if terminal is None or terminal[0] != win:
                    return result('refuted', 'opponent has an escaping reply',
                                  counterexample=dict(fen=fen, reply=reply.uci(), terminal=terminal))
                # Certify that the winning continuation is observable, rather
                # than selecting a different hidden-world strategy implicitly.
                king = after.king(not side)
                if king is not None:
                    view = observation(after, side)
                    captures = sorted(m.uci() for m in fow_moves(after) if m.to_square == king)
                    if view[king] != ('k' if side else 'K') or not captures:
                        return result('ineligible', 'winning capture not privately available')
                else:
                    captures = []
                replies.append(dict(reply=reply.uci(), terminal=terminal,
                                    visibleKingCaptures=captures))
            completed.append(dict(fen=fen, terminal=None, replies=replies))
        # A complete traversal that overruns its deadline is not published.
        if time.monotonic() >= deadline:
            raise BudgetExpired
        return result('proved', 'all replies in every exact private world lose')
    except BudgetExpired:
        return result('incomplete', 'budget exhausted; retain the original policy')
