"""Forecast returning to a previous position using only one player's observations."""
from collections import defaultdict

PIECES = "pnbrqk"


def placement(view, white):
    own = PIECES.upper() if white else PIECES
    return sum((own.index(piece) + 1) << (3 * sq)
               for sq, piece in enumerate(view) if piece in own)


def enemy_facts(view, white):
    """An integer mask of visible squares and six masks of observed enemy men."""
    enemies = PIECES if white else PIECES.upper()
    seen = 0
    masks = [0] * 6
    for sq, piece in enumerate(view):
        if piece != "?":
            seen |= 1 << sq
        if piece in enemies:
            masks[enemies.index(piece)] |= 1 << sq
    return seen, masks


class DrawHistory:
    def __init__(self, white):
        self.white = white
        self.past = defaultdict(list)

    def remember(self, ply, view, previous_view=None, own_move=None):
        key = placement(view, self.white)
        self.past[key].append((ply, enemy_facts(view, self.white), previous_view, own_move))

    def alternatives(self, ply, view, menu):
        own = PIECES.upper() if self.white else PIECES
        now = placement(view, self.white)
        current_facts = None
        result = {}
        for move in menu:
            src, dst = move.from_square, move.to_square
            piece = view[src]
            assert piece in own and view[dst] != "?"
            if view[dst] != "-" or piece.lower() == "p" or (piece.lower() == "k" and abs(src-dst)==2):
                continue
            code = own.index(piece) + 1
            after = now ^ (code << (3*src)) ^ (code << (3*dst))
            history = self.past.get(after, ())
            if len(history) < 2:
                continue
            if current_facts is None:
                current_facts = enemy_facts(view, self.white)
            seen, enemy = current_facts
            compatible = []
            same = 0
            uci = move.uci()
            for step, (old_seen, old_enemy), old_view, old_move in history:
                common = seen & old_seen
                if any((a ^ b) & common for a, b in zip(enemy, old_enemy)):
                    continue
                compatible.append(step)
                same += old_view == view and uci == old_move
            recent = len(compatible)>=2 and ply+1-compatible[-2]<=12
            result[uci] = (min(len(history),4), min(len(compatible),3), min(same,2), int(recent))
        return result


def probability(model, features, *, full=True):
    if features is None:
        return 0.
    base = model["base"].get(str(features[0]), model["overall"])
    if not full:
        return base
    if features[1] < 2:
        return 0.
    return model["detail"].get(",".join(map(str,features)), base)


def recommend(model, features, row, menu):
    """Adjust a fully supported searched alternative while preserving the king-risk check."""
    native = row["move"]
    guard = row.get("kingGuard") or {}
    values = guard.get("values") or {}
    counts = guard.get("counts") or {}
    if (not features or not guard.get("completed") or row.get("error")
            or row.get("source") not in ("search","search_checkpoint") or native not in values
            or native not in counts or set(counts)!=menu
            or guard.get("endpoint") != row["ply"] or guard.get("digest") != row["digest"]):
        return native
    n, danger = counts[native]
    if n <= 0 or n != guard["worlds"]:
        return native
    adjustment = {m:-probability(model,features.get(m))*q for m,q in values.items()}
    def adjusted(m):
        return values[m]+adjustment[m]
    permitted = [m for m in values if m in counts and counts[m][0]==n and counts[m][1]<=danger
                 and adjustment[m]-adjustment[native]>=.03 and adjusted(m)-adjusted(native)>=.03]
    return min(permitted,key=lambda m:(-adjusted(m),m),default=native)
