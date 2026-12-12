"""Action-specific king exposure from the acting player's own observations."""
import math

import chess


GEOMETRY = (
    "raw_risk", "log_sample_size", "ply", "visible_fraction", "king_move", "castle",
    "captures_visible", "native_value_gap", "log_actions",
    "open_diagonal", "open_orthogonal", "hidden_knight", "hidden_pawn", "hidden_king",
    "visible_attackers", "unknown_diagonal_near", "unknown_orthogonal_near",
)
HISTORY = (
    "recent_diagonal_contact", "recent_orthogonal_contact", "recent_knight_contact",
    "recent_pawn_contact", "recent_king_contact", "recent_clear_diagonal", "recent_clear_orthogonal",
    "recent_clear_leaper", "unseen_diagonal", "unseen_orthogonal",
    "recent_capture_on_attack_line", "recent_capture_near_king", "sightings_just_lost",
)
RAYS = ((1, 1), (1, -1), (-1, 1), (-1, -1), (1, 0), (-1, 0), (0, 1), (0, -1))
EMPTY = "-"


class Sightings:
    def __init__(self, white):
        self.white = white
        self.ply = -1
        self.view = ""
        self.seen = [-1] * 64
        self.pieces = ["?"] * 64
        self.captures = [-1] * 64
        self.lost = 0

    def accept(self, view):
        if len(view) != 64:
            raise ValueError("Expected a 64-square private view")
        self.ply += 1
        enemy_moved = self.ply > 0 and (self.ply % 2 == 0) == self.white
        self.lost = 0
        for sq, piece in enumerate(view):
            old = self.view[sq] if self.view else "?"
            if enemy_moved and old.isalpha():
                if old.isupper() == self.white and (not piece.isalpha() or piece.isupper() != self.white):
                    self.captures[sq] = self.ply
                if old.isupper() != self.white and piece == "?":
                    self.lost += 1
            if piece != "?":
                self.seen[sq] = self.ply
                self.pieces[sq] = piece
        self.view = view


def proposals(row):
    g = row.get("kingGuard") or {}
    if (row.get("source") != "search" or row.get("error") or not g.get("completed")
            or (g["endpoint"], g["digest"]) != (row["endpoint"], row["digest"])):
        return []
    move = row["move"]
    n = g["worlds"]
    values = g["values"]
    fully_seen = {m for m, (seen, lost) in g["counts"].items()
                  if seen == n and 0 <= lost <= n and math.isfinite(values.get(m, math.nan))}
    if not n or move not in fully_seen:
        return []
    others = (m for m in fully_seen if m != move and values[m] >= values[move] - .20)
    return [move, *sorted(others, key=lambda m: (-values[m], m))[:3]]


def describe(memory, move, row):
    white = memory.white
    view = list(memory.view)
    guard = row["kingGuard"]
    src, dst = chess.parse_square(move[:2]), chess.parse_square(move[2:4])
    piece, captured = view[src], view[dst]
    if not piece.isalpha() or piece.isupper() != white or captured == "?":
        raise ValueError("Move conflicts with private observation")
    king_move = piece.lower() == "k"
    castle = king_move and abs(src-dst) == 2
    view[src] = EMPTY
    new_piece = move[4] if len(move) == 5 else piece.lower()
    view[dst] = new_piece.upper() if white else new_piece
    if castle:
        rook = src + 3 if dst > src else src - 4
        view[(src+dst)//2], view[rook] = view[rook], EMPTY
    if piece.lower() == "p" and src%8 != dst%8 and captured == EMPTY:
        view[dst + (-8 if white else 8)] = EMPTY
    king = view.index("K" if white else "k")
    x, y = king%8, king//8
    n, loss = guard["counts"][move]
    z = dict.fromkeys(GEOMETRY + HISTORY, 0.)
    z.update(raw_risk=loss/n, log_sample_size=math.log1p(n), ply=min(memory.ply,200)/100,
             visible_fraction=(64-memory.view.count("?"))/64, king_move=king_move, castle=castle,
             captures_visible=captured.isalpha(), native_value_gap=guard["values"][move]-guard["values"][row["move"]],
             log_actions=math.log1p(len(guard["counts"])), sightings_just_lost=memory.lost)

    def inspect(sq, kind, attackers, distance):
        value = view[sq]
        if value != "?":
            if value.isalpha() and value.isupper()!=white and value.lower() in attackers:
                z["visible_attackers"] += 1
            return value == EMPTY
        sliding = kind in ("diagonal","orthogonal")
        weight = 1/distance
        if sliding:
            z["open_"+kind] += weight
            z["unknown_"+kind+"_near"] += distance <= 2
        else:
            z["hidden_"+kind] += 1
        last = memory.seen[sq]
        if last < 0:
            if sliding:
                z["unseen_"+kind] += weight
        else:
            recency = 2**(-(memory.ply-last)/4)
            old = memory.pieces[sq]
            if old.isalpha() and old.isupper()!=white and old.lower() in attackers:
                z["recent_"+kind+"_contact"] += weight*recency
            elif old == EMPTY:
                z["recent_clear_"+(kind if sliding else "leaper")] += weight*recency
        if memory.captures[sq] >= 0:
            proximity = 2**(-(memory.ply-memory.captures[sq])/4)
            if sliding:
                z["recent_capture_on_attack_line"] += proximity*weight
            if distance <= 2:
                z["recent_capture_near_king"] += proximity
        return True

    for dx,dy in RAYS:
        diagonal = dx != 0 and dy != 0
        for d in range(1,8):
            cx, cy = x+dx*d, y+dy*d
            if not (0<=cx<8 and 0<=cy<8):
                break
            if not inspect(cy*8+cx, "diagonal" if diagonal else "orthogonal", "bq" if diagonal else "rq", d):
                break
    for kind, squares, attackers in (("knight",chess.BB_KNIGHT_ATTACKS[king],"n"),
                                     ("king",chess.BB_KING_ATTACKS[king],"k"),
                                     ("pawn",chess.BB_PAWN_ATTACKS[white][king],"p")):
        for sq in chess.scan_forward(squares):
            inspect(sq,kind,attackers,1)
    return [float(z[name]) for name in GEOMETRY + HISTORY]


def probability(model, x, offset):
    logits = offset + model["intercept"] + sum(w*(v-m)/s for w,v,m,s in
        zip(model["weights"],x[:len(model["weights"])],model["mean"],model["scale"],strict=True))
    return 1/(1+math.exp(-max(-40.,min(40.,logits))))


def select(moves, scores, raw, values):
    eligible = [i for i in range(1,len(moves)) if scores[i] <= scores[0]-.04 and raw[i] <= raw[0]+.15]
    return min(eligible, key=lambda i:(scores[i],-values[i],moves[i]), default=0)
