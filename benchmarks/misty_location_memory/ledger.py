"""Retain one enemy location only through privately certified transitions."""
from copy import deepcopy
import time

import chess

from benchmarks.misty_bridge.adapter import decode
from benchmarks.misty_hidden_captor.policy import check, Expired, infer


class Ledger:
    def __init__(self, side):
        self.side = side
        self.current = None
        self.ply = -1
        self.fact = None

    def snapshot(self):
        return deepcopy(self.fact)

    def observe(self, text, ply, *, end, now=time.monotonic):
        assert ply == self.ply+1
        before = self.current; previous = self.snapshot()
        self.current = text; self.ply = ply
        # On interruption drop uncertain information; never publish an old
        # certificate under the new endpoint.
        self.fact = None
        report = dict(ply=ply, completed=False, reason='initial', certifiedOtherMover=None)
        try:
            check(end, now)
            if before is None:
                report['completed'] = True; return report
            _, old = decode(before); _, new = decode(text)
            own_turn = (ply % 2 == 1) == self.side
            retained = previous
            if retained is not None:
                square = retained['square']
                if text[square] != '?':
                    observed = new.get(square)
                    if observed is not None and observed.color != self.side:
                        retained['types'] = [observed.piece_type]
                        report['reason'] = 'current direct observation'
                    else:
                        retained = None; report['reason'] = 'location observed empty or own'
                elif own_turn:
                    # Opponents cannot move during our turn. A tracked pawn
                    # cannot be an EP victim: its last certified enemy move was
                    # a capture, or a different piece was proven to have moved.
                    report['reason'] = 'own turn; enemy location unchanged'
                else:
                    vacated = [s for s, piece in old.items() if piece.color != self.side
                               and s != square and text[s] == '-']
                    # Castling may move king AND rook. A rook outside the four
                    # home corners cannot be a castling mover in this referee.
                    # Keep kings and corner rooks excluded conservatively.
                    non_castling = len(vacated) == 1 and (
                        old[vacated[0]].piece_type in (
                            chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.QUEEN)
                        or (old[vacated[0]].piece_type == chess.ROOK and
                            vacated[0] not in (chess.A1, chess.H1, chess.A8, chess.H8)))
                    if non_castling:
                        report.update(reason='different known non-castling enemy moved',
                                      certifiedOtherMover=chess.square_name(vacated[0]))
                    else:
                        retained = None; report['reason'] = 'ambiguous enemy transition; expired'
            if not own_turn:
                fresh = infer(before, text, self.side, end=end, now=now)
                if fresh is not None:
                    retained = dict(square=fresh['square'], squareName=fresh['squareName'],
                                    types=fresh['types'], sourcePly=ply)
                    report['reason'] = 'new hidden non-pawn capture'
            check(end, now)
            if retained is not None:
                retained.update(certifiedThroughPly=ply, locationCertain=True, probability=None,
                                lastProof=report['reason'], otherMover=report['certifiedOtherMover'])
            self.fact = retained; report['completed'] = True
            return report
        except Expired:
            report['reason'] = 'deadline; expired'; return report
