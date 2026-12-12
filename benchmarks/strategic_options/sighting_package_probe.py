"""Exercise the released Python integration on private histories using an explicitly empty ledger."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import sys
from time import monotonic

root, fixtures = map(Path, sys.argv[1:])
sys.path[:0] = [str(root), str(root/"correctness/source/src"), str(root/"runtime/site-packages")]
import chess
from sighting_player import SightingEnumerator


class EmptyLedger:
    def size(self):
        return 0

    def stats(self):
        return (0, 0, 0, True, False, 1)


def replay(case):
    enumerator = SightingEnumerator.__new__(SightingEnumerator)
    enumerator.native = EmptyLedger()
    enumerator.seed = case["seed"]
    enumerator.side = case["side"] == "white"
    enumerator.cold_used = False
    enumerator.carried = []
    enumerator.published = []
    enumerator.game_clock = case["clock"]
    enumerator.views = []
    enumerator.own_actions = []
    enumerator.events = []
    enumerator.snapshot = None
    receipts = []
    for index, segment in enumerate([case["initial"], *case["future"]]):
        if index and not enumerator.carried:
            break
        if index:
            assert segment["views"][0] == enumerator.views[-1]
        else:
            enumerator.record(segment["views"][0], "-")
        for text, own in zip(segment["views"][1:], segment["own"], strict=True):
            enumerator.record(text, own)
            enumerator.events.append(None)
        enumerator.digest = sha256("".join(enumerator.views).encode()).hexdigest()
        enumerator.published = []
        report = {}
        enumerator.regenerate(report, monotonic()+4)
        receipts.append(report)
        if enumerator.size:
            roots = enumerator.sample_root_fens(n=32, rng=Random(0))
            assert set(roots) == set(enumerator.iter_positions()) == {w["fen"] for w in report["witnesses"]}
            for change in (dict(generation=2), dict(endpoint=-1), dict(digest="old")):
                try:
                    enumerator.validate(replace(enumerator.snapshot, **change))
                except ValueError:
                    pass
                else:
                    raise AssertionError("stale recovery accepted")
    # When the native ledger resumes, roots must come from it again.
    class Restored(EmptyLedger):
        def size(self): return 1
        def get_by_index(self, indices): return [chess.STARTING_FEN for i in indices]
    enumerator.native = Restored()
    assert list(enumerator.iter_positions()) == [chess.STARTING_FEN]
    return dict(id=case["id"], steps=receipts)


if __name__ == "__main__":
    print(json.dumps([replay(case) for case in json.loads(fixtures.read_text())]))

