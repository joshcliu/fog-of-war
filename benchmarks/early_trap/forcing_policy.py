"""Bounded private-root attack comparison for an optional research controller."""
from collections import Counter
import ctypes
from pathlib import Path
from time import monotonic


class ForcingMoves:
    def __init__(self, library):
        self.library = ctypes.CDLL(str(library))
        self.query = self.library.attack_moves
        self.query.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t)
        self.query.restype = ctypes.c_int
        self.buffer = ctypes.create_string_buffer(4096)

    def labels(self, fen):
        if self.query(fen.encode(), self.buffer, len(self.buffer)):
            raise ValueError("Invalid private root or action table exceeded its buffer")
        return {line[:-1]: line[-1] for line in self.buffer.value.decode().splitlines()}


def choose(row, legal, oracle, deadline, now=monotonic):
    """Commit only a completed estimate on a current set of compatible boards."""
    original = row["move"]
    guard = row.get("kingGuard") or {}
    roots = list(dict.fromkeys(row.get("roots") or []))
    snapshot = row.get("snapshot") or {}
    exact = snapshot.get("coverage") == "exact" and snapshot.get("size") == len(roots)
    if (row.get("source") not in ("search", "search_checkpoint") or row.get("error")
            or row["inputClockSeconds"] < 15 or not roots or (len(roots) < 8 and not exact)
            or not guard.get("completed") or guard.get("endpoint") != row["ply"]
            or guard.get("digest") != row["digest"]):
        return original, {"status": "ineligible"}

    counts = guard["counts"]
    worlds = guard["worlds"]
    if not worlds or set(counts) != legal or original not in counts or counts[original][0] != worlds:
        return original, {"status": "unaligned"}
    wins = Counter()
    for fen in roots:
        if now() >= deadline:
            return original, {"status": "deadline"}
        labels = oracle.labels(fen)
        if labels.keys() != legal:
            return original, {"status": "unaligned"}
        wins.update(action for action in legal if labels[action] == "W")

    extra = max(1 if exact else 2, (len(roots) + 7) // 8)
    values = guard.get("values") or {}
    eligible = [a for a in legal if counts[a][0] == worlds and counts[a][1] <= counts[original][1]
                and wins[a] >= wins[original] + extra]
    chosen = min(eligible, key=lambda a: (-wins[a], counts[a][1], -values.get(a, -1000), a),
                 default=original)
    if now() >= deadline:
        return original, {"status": "deadline"}
    return chosen, dict(status="changed" if chosen != original else "completed",
                        roots=len(roots), exact=exact, originalWins=wins[original],
                        selectedWins=wins[chosen], originalLosses=counts[original][1],
                        selectedLosses=counts[chosen][1], guardWorlds=worlds)


def install(library=None, *, enabled=False):
    if not enabled:
        return
    from benchmarks.misty_catastrophe_shortcircuit import policy as native
    parent = native.Controller
    oracle = ForcingMoves(library or Path(__file__).with_name("forcing.so"))

    class ForcingAttackController(parent):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.forcing_attack_used = False

        def play(self, observations, clock, increment, fixed_iterations=None):
            start = monotonic()
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if self.forcing_attack_used or move is None or fixed_iterations is not None or clock < 15:
                return move, row
            original = move.uci()
            snap = self.enum.snapshot
            if (snap is None or self.own != move or self.decision != (snap, original)
                    or (snap.endpoint, snap.digest) != (row.get("endpoint"), row.get("digest"))
                    or row.get("source") not in ("search", "search_checkpoint")):
                return move, row
            begin = monotonic()
            deadline = min(begin + .010, start + min(clock, row["budgetSeconds"]) - .018)
            choice, report = original, {"status": "deadline"}
            if begin < deadline:
                legal = {m.uci(): m for m in self.history.legal_moves()}
                try:
                    choice, report = choose(row, legal.keys(), oracle, deadline)
                except ValueError:
                    choice, report = original, {"status": "unaligned"}
                if choice != original:
                    if monotonic() < deadline:
                        move = self.own = legal[choice]
                        self.decision = (snap, choice)
                        row["move"] = choice
                        self.forcing_attack_used = True
                    else:
                        choice, report = original, {"status": "deadline"}
            row["forcingAttack"] = dict(**report, original=original, chosen=choice,
                endpoint=snap.endpoint, digest=snap.digest, elapsed=monotonic() - begin,
                allowance=max(0., deadline - begin))
            row["decisionSeconds"] = monotonic() - start
            return move, row

    native.Controller = ForcingAttackController
