"""Passive, conservative repetition witnesses from private exact beliefs.

Not imported by any bot. A caller must establish that its belief began with the
complete public initial position and that its truncation flag is sticky. This
module never treats a retained or unfinished singleton as an exact position.
"""
from collections import Counter
from dataclasses import dataclass

import chess
from referee import FowBoard, fow_moves, outcome, position_key


@dataclass(frozen=True)
class Witness:
    ply: int
    fen: str
    origin: str


def repetition_result(board, counts):
    """Return a known repetition draw, preserving referee terminal priority."""
    key = position_key(board)
    prior = counts[key]
    if prior < 2:
        return None
    prospective = Counter(counts)
    prospective[key] += 1
    terminal = outcome(board, prospective)
    if terminal != ('1/2-1/2', 'Threefold repetition'):
        return None
    return dict(value=0.0, reason=terminal[1], priorKnownOccurrences=prior)


class ExactHistory:
    """Lower bound on past occurrence counts, never a reconstructed full history.

    Methods consume only private decision certificates and the player's own
    moves. Repeated calls at the same endpoint are idempotent. Conflicting
    certificates and out-of-order input are rejected instead of being repaired.
    Losing support disables future exact certificates; past witnesses remain
    valid. New instances must start with independently verified complete origin.
    """
    def __init__(self, side, *, complete_origin):
        if complete_origin is not True:
            raise ValueError('Complete initial support must be established')
        self.side = side
        self.support_lost = False
        self.witnesses = {}
        self.counts = Counter()
        self.current = None
        self.ply = -1
        self.certificate = None
        self.committed = None

    def _remember(self, board, ply, origin):
        key = position_key(board)
        if ply in self.witnesses:
            old = self.witnesses[ply]
            if position_key(FowBoard(old.fen)) != key:
                raise ValueError('Conflicting position for one endpoint')
            return
        self.witnesses[ply] = Witness(ply, board.fen(en_passant='fen'), origin)
        self.counts[key] += 1

    def observe(self, row):
        """Observe a published private snapshot, without accepting referee truth."""
        ply = row['ply']
        snapshot = row['snapshot']
        roots = tuple(row['roots'])
        if not isinstance(ply, int) or ply < 0 or ply % 2 != int(not self.side):
            raise ValueError('Invalid own-turn endpoint')
        if (row['endpoint'] != ply or snapshot['endpoint'] != ply
                or snapshot['digest'] != row['digest']
                or snapshot['size'] != row['currentWorlds']
                or row.get('error') is not None):
            raise ValueError('Stale or inconsistent published snapshot')
        certificate = (ply, row['digest'], snapshot['generation'],
                       snapshot['size'], snapshot['coverage'], roots,
                       row['enumerationComplete'], row['truncated'],
                       row['droppedContinuations'])
        if ply == self.ply:
            if certificate != self.certificate:
                raise ValueError('Changed certificate at the same endpoint')
            return
        if ply < self.ply:
            raise ValueError('Out-of-order private history')
        self.ply, self.certificate = ply, certificate
        self.current, self.committed = None, None
        self.support_lost |= bool(row['truncated'] or row['droppedContinuations'])
        exact = (snapshot['coverage'] == 'exact'
                 and row['enumerationComplete'] and not self.support_lost
                 and snapshot['size'] == 1 and len(roots) == 1)
        if not exact:
            return
        board = FowBoard(roots[0])
        if (board.turn != self.side or len(board.pieces(chess.KING, True)) != 1
                or len(board.pieces(chess.KING, False)) != 1):
            raise ValueError('Invalid exact current board')
        self.current = board
        self._remember(board, ply, 'exact complete private singleton')

    def proposals(self):
        """Known draw moves and their witnesses; no policy selection or changes."""
        if self.current is None or self.committed is not None:
            return {}
        # A real game cannot continue from an already terminal position.
        if outcome(self.current, self.counts) is not None:
            raise ValueError('Private witnesses already establish a terminal turn')
        result = {}
        for move in fow_moves(self.current):
            post = self.current.copy(stack=False)
            post.push(move)
            hit = repetition_result(post, self.counts)
            if hit is not None:
                key = position_key(post)
                result[move.uci()] = dict(hit, witnessPlies=sorted(
                    ply for ply, w in self.witnesses.items()
                    if position_key(FowBoard(w.fen)) == key))
        return result

    def commit(self, move_uci):
        """Record an actually played own move, not a hypothetical search move."""
        if self.ply < 0:
            raise ValueError('No private endpoint')
        if self.committed is not None:
            if self.committed != move_uci:
                raise ValueError('Conflicting own moves at one endpoint')
            return
        if self.current is not None:
            move = chess.Move.from_uci(move_uci)
            if move not in fow_moves(self.current):
                raise ValueError('Own move incompatible with exact private board')
            post = self.current.copy(stack=False)
            post.push(move)
            self._remember(post, self.ply + 1, 'own move from exact private singleton')
        self.committed = move_uci
