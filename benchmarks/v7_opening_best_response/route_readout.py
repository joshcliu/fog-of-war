"""Spend two successive decisions on a concealed setup and its positional continuation."""
import math


MODES = ("ordinary", "setup", "follow", "both")


def alternative(menu, native, setting_up):
    if not menu:
        return None
    if native not in menu or any(len(row) != 7 or not all(map(math.isfinite, row)) for row in menu.values()):
        raise ValueError("Malformed private search menu")
    utility, board, _, hidden, capture, loss, win = menu[native]
    if capture > 0 or len(native) > 4:
        return None
    best = None
    for move, (u, v, _, h, gain, l, w) in sorted(menu.items()):
        if move == native or len(move) > 4 or gain > 0 or l > loss or w < win:
            continue
        if setting_up and h <= hidden + 1e-9:
            continue
        # Both inputs are values from the frozen search in the mover's units.
        # Charge the full shortfall under its solved opponent strategy.
        surplus = v - board - max(0., utility - u)
        if surplus <= 1e-9:
            continue
        rank = (surplus, u)
        if best is None or rank > best[0]:
            best = (rank, move)
    return best[1] if best is not None else None


class PairPolicy:
    def __init__(self, mode):
        if mode not in MODES:
            raise ValueError("Unknown two-decision mode")
        self.mode = mode
        self.start = None

    def choose(self, turn, source, native, menu):
        if self.start is None:
            if not (2 <= turn <= 6 and source == "search"):
                return native, None
            other = alternative(menu, native, True)
            if other is None:
                return native, None
            self.start = turn
            phase = "setup"
        elif turn == self.start + 1:
            phase = "follow"
            other = alternative(menu, native, False) if source == "search" else None
        else:
            return native, None
        used = other is not None and self.mode in (phase, "both")
        return other if used else native, dict(phase=phase, native=native, alternative=other, used=used)
