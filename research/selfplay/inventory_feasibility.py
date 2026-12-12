"""Necessary historical inventory constraints, never a reachability certificate.

Captures come exclusively from our executed legal moves and private views. A
promotion changes type but does not create a unit. Original bishops remain on
their square color, including at capture. No model or referee state is used.
"""
from dataclasses import dataclass

import chess

from .joint_belief import InventoryStream


@dataclass(frozen=True)
class InventoryFacts:
    side: bool
    ply: int
    enemy_total: int
    captures: tuple  # (lowercase type, actual destination-square color)

    @property
    def enemy_moves(self):
        return self.ply // 2 if self.side else (self.ply + 1) // 2


class HistoryInventory(InventoryStream):
    def __init__(self, side):
        super().__init__(side)
        self.typed_captures = []
        self.ply = -1

    def observe(self, view):
        event = super().observe(view)
        self.ply += 1
        assert len(self.typed_captures) == 16 - self.enemy_total
        return event

    def record_move(self, uci):
        previous = len(self.captures)
        super().record_move(uci)
        if len(self.captures) != previous:
            square = chess.Move.from_uci(uci).to_square
            color = (chess.square_file(square) + chess.square_rank(square)) % 2
            self.typed_captures.append((self.captures[-1], color))

    def facts(self):
        if self.ply < 0 or self.pending_capture:
            raise ValueError('Facts require the current observation after any own capture')
        return InventoryFacts(self.stream.side, self.ply, self.enemy_total,
                              tuple(self.typed_captures))


def inventory_reasons(combined, enemy_moves):
    """combined counts include living AND captured enemy units.

The ordering is pawn, knight, bishop-color0, bishop-color1, rook, queen, king.
Excess above native counts requires distinct promoted pawns. Each promotion
requires at least five moves by that pawn from the fixed initial position.
These bounds are necessary, not sufficient for any legal history.
"""
    if len(combined) != 7 or any(type(x) is not int or x < 0 for x in combined):
        raise ValueError('Expected seven nonnegative integer counts')
    if type(enemy_moves) is not int or enemy_moves < 0:
        raise ValueError('Expected nonnegative enemy move count')
    p, n, b0, b1, r, q, k = combined
    minimum = sum(max(0, count - native) for count, native in
                  ((n, 2), (b0, 1), (b1, 1), (r, 2), (q, 1)))
    reasons = []
    if sum(combined) != 16:
        reasons.append('unit_conservation')
    if k != 1:
        reasons.append('king_conservation')
    if p + minimum > 8:
        reasons.append('pawn_promotion_inventory')
    if 5 * minimum > enemy_moves:
        reasons.append('promotion_move_lower_bound')
    return dict(reasons=reasons, minimumPromotions=minimum,
                pawnUnits=p, availablePromotionPawns=8-p,
                combinedCounts=list(combined), enemyMoves=enemy_moves)


def analyze_placement(tokens, facts):
    """Tokens are canonical enemy piece types, 0 empty and 1..6 pawn..king."""
    values = [int(x) for x in tokens]
    if len(values) != 64 or any(v != original or not 0 <= v <= 6
                                for v, original in zip(values, tokens)):
        raise ValueError('Expected exactly 64 integral placement tokens')
    if len(facts.captures) + facts.enemy_total != 16:
        raise ValueError('Private ledger count is inconsistent')
    combined = [0] * 7

    def add(piece, color):
        index = {'p': 0, 'n': 1, 'r': 4, 'q': 5, 'k': 6}.get(piece)
        if piece == 'b':
            index = 2 + color
        if index is None or color not in (0, 1):
            raise ValueError('Invalid captured piece')
        combined[index] += 1

    for canonical, token in enumerate(values):
        if token:
            square = canonical if facts.side else canonical ^ 56
            add('pnbrqk'[token-1], (square % 8 + square // 8) % 2)
    for piece, color in facts.captures:
        add(piece, color)
    result = inventory_reasons(combined, facts.enemy_moves)
    result['survivingUnits'] = sum(v > 0 for v in values)
    if result['survivingUnits'] != facts.enemy_total:
        result['reasons'].append('private_survivor_count')
    return result
