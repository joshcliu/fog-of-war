"""Spend a fixed share of existing Fogitos expansions on replies to plausible exchanges."""
ENABLED = False
PIECE_VALUES = (0, 1, 3, 3, 5, 9, 0)
counts = {}


def reset():
    counts.clear()
    counts.update(offers=0, slots=0, replaced=0, same=0, stale=0)


class Frontier:
    def __init__(self):
        self.pending = {}
        self.selections = 0

    def observe(self, root, board, children, values, white_perspective):
        direction = 1 if board.turn == white_perspective else -1
        threshold = max(direction*v for v in values) - .125
        best = None
        for (frm, to, promotion, node, terminal, *_), v in zip(children, values, strict=True):
            score = direction*v
            if terminal or score < threshold:
                continue
            captured = board.piece_type_at(to)
            # En passant wins only one pawn, below the declared tactical threshold.
            gain = PIECE_VALUES[captured or 0] + (PIECE_VALUES[promotion]-1 if promotion else 0)
            if gain < 3:
                continue
            key = (-score, -gain, frm, to, promotion, node)
            if best is None or key < best:
                best = key
        if best is not None:
            self.pending[root] = best[-1]
            counts["offers"] += 1

    def choose(self, root, native, engine):
        self.selections += 1
        if self.selections % 4 or root not in self.pending:
            return native
        counts["slots"] += 1
        candidate = self.pending.pop(root)
        if candidate == native:
            counts["same"] += 1
            return native
        if engine.node_is_terminal(candidate) or engine.node_children(candidate)[1]:
            counts["stale"] += 1
            return native
        counts["replaced"] += 1
        return candidate
