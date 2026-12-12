"""Expand a plausible attack on our king while there is still a defensive decision."""
import chess

ENABLED = False
counts = {}


def reset():
    counts.clear()
    counts.update(selections=0, probes=0, queued=0, slots=0, redirected=0, alreadySelected=0, stale=0)


class ThreatReply:
    def __init__(self, capture_frontier):
        self.captures = capture_frontier
        self.threats = {}

    def observe(self, root, board, children, values, white_perspective):
        self.captures.observe(root, board, children, values, white_perspective)
        if board.turn == white_perspective or root in self.threats:
            return
        # Leaf values are signed for the root player. The opponent prefers the minimum.
        limit = min(values) + .125
        ordered = sorted((value, *child[:4]) for child, value in zip(children, values, strict=True)
                         if not child[4] and value <= limit)
        for _, source, target, promotion, node in ordered[:3]:
            counts["probes"] += 1
            # Uses only the board already being simulated. gives_check handles rook
            # movement on castling, en passant discoveries and the promoted piece.
            if board.gives_check(chess.Move(source, target, promotion or None)):
                self.threats[root] = node
                counts["queued"] += 1
                break

    def choose(self, root, native, engine):
        counts["selections"] += 1
        if (self.captures.selections + 1) % 4 == 0 and root in self.threats:
            candidate = self.threats.pop(root)
            counts["slots"] += 1
            if not engine.node_is_terminal(candidate) and not engine.node_children(candidate)[1]:
                self.captures.selections += 1
                counts["alreadySelected" if candidate == native else "redirected"] += 1
                return candidate
            counts["stale"] += 1
        return self.captures.choose(root, native, engine)
