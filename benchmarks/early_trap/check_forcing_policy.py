"""Replay every archived turn up to the first attack and check real controller bookkeeping."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap import forcing_policy as candidate
from benchmarks.misty_catastrophe_shortcircuit import policy as native
from benchmarks.submission_composition.study import read, save, sha


class RecordedParent:
    def __init__(self):
        self.row = {}

    def play(self, observations, clock, increment, fixed_iterations=None):
        row = deepcopy(self.row)
        move = chess.Move.from_uci(row["move"])
        snap = SimpleNamespace(endpoint=row["endpoint"], digest=row["digest"])
        self.enum = SimpleNamespace(snapshot=snap)
        self.own = move
        self.decision = snap, row["move"]
        menu = [chess.Move.from_uci(k) for k in (row.get("kingGuard") or {}).get("counts", {})]
        self.history = SimpleNamespace(legal_moves=lambda: menu)
        return move, row


def verify(base):
    records = read(base / "private-offers.json")
    library = base / "forcing.so"
    stats = Counter()
    checked_boundary = False
    with patch.object(native, "Controller", RecordedParent):
        candidate.install()
        assert native.Controller is RecordedParent
        candidate.install(library, enabled=True)
        for g in records:
            subject = native.Controller()
            offer = g["first"]
            used = False
            for row in map(json.loads, (ROOT / g["game"]["folder"] / "opponent.jsonl").read_text().splitlines()):
                subject.row = row
                # Freeze wrapper overhead and offer spare time for deterministic agreement.
                with patch.object(candidate, "monotonic", return_value=monotonic()):
                    move, returned = subject.play([], row["inputClockSeconds"], 2.)
                expected = offer["choice"] if offer and row["ply"] == offer["ply"] else row["move"]
                assert move.uci() == expected, (g["game"], row["ply"], expected, returned.get("forcingAttack"))
                assert move == subject.own and subject.decision == (subject.enum.snapshot, expected)
                trace = returned.get("forcingAttack") or {}
                if expected != row["move"]:
                    used = True
                    stats["switches"] += 1
                    assert trace["status"] == "changed"
                    if not checked_boundary:
                        # After a timeout or a completion of only part of the roots, keep all native state.
                        for window in ([-10., 0., 0., 0.], [0., 0., .050, .050]):
                            probe = native.Controller()
                            probe.row = row
                            ticks = iter(window)
                            with patch.object(candidate, "monotonic", side_effect=lambda: next(ticks,window[-1])):
                                preserved, aborted = probe.play([], row["inputClockSeconds"], 2.)
                            assert preserved.uci() == row["move"] and not probe.forcing_attack_used
                            assert probe.decision == (probe.enum.snapshot, row["move"])
                        oracle = candidate.ForcingMoves(library)
                        legal = set(row["kingGuard"]["counts"])
                        step = iter([0., 1.])
                        a, ended = candidate.choose(row, legal, oracle, .5, now=lambda: next(step,1.))
                        assert a == row["move"] and ended["status"] == "deadline"
                        checked_boundary = True
                elif used:
                    assert not trace
                    stats["subsequentUnchanged"] += 1
                assert used == subject.forcing_attack_used
                stats["decisions"] += 1
            stats["games"] += 1
    assert checked_boundary and stats["switches"] == sum(bool(r["first"]) for r in records)
    save(base / "controller-parity.json", dict(source=sha(Path(candidate.__file__)), library=sha(library), counts=stats,
        defaultOff=True, originalRetainedOnDeadline=True, preservedOwnMoveBookkeeping=True, historicalCpuDeadlinesSimulated=True))
    print(stats)


if __name__ == "__main__":
    with compute_slot("check optional forcing policy, expiry, and action bookkeeping"):
        verify(Path(sys.argv[1]))
