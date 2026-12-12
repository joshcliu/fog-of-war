"""Private observation and own-action keys for a contingent Fog of War opening policy."""
import hashlib


class OpeningHistory:
    def __init__(self, white):
        self.hash = hashlib.sha256(b"white" if white else b"black")
        self.ply = -1
        self.white = white

    def observe(self, view):
        self.ply += 1
        if self.ply < 16:
            if len(view) != 64:
                raise ValueError("Expected a complete private view")
            self.hash.update(b"V" + view.encode("ascii"))

    def own_move(self, uci):
        if self.ply < 16:
            if (self.ply % 2 == 0) != self.white or len(uci) not in (4, 5):
                raise ValueError("Inconsistent own move in opening transcript")
            self.hash.update(b"M" + uci.encode("ascii") + b";")

    def key(self):
        return self.hash.hexdigest() if 0 <= self.ply < 16 else None
