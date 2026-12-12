"""Run the candidate's actual packaged decision wrapper on recorded private inputs."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.position_leverage.ranked_package import OUT
from benchmarks.position_leverage.time_mixed_choice import samples
from benchmarks.position_leverage.hidden_defenses import offers as reference_offers
from benchmarks.submission_composition.study import read, save, sha


def qualify(plan):
    receipt = ROOT/plan["localQualification"]
    assert not receipt.exists() and sha(OUT) == plan["archiveSha256"]
    source = read(ROOT/plan["discovery"]/"protocol.json")
    specimens = read(ROOT/plan["discovery"]/"private.json")
    ranks = read(ROOT/plan["rankPlan"])["choices"]
    for name, expected in source["pins"].items():
        assert sha(ROOT/name) == expected, name

    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(OUT) as archive:
        for file in ("hidden_attacks_controller.py", "hidden_attacks_detector.py",
                     "hidden_attacks_policy.py", "king_information_policy.py"):
            archive.extract(file, tmp)
        sys.path.insert(0, tmp)
        import hidden_attacks_controller as controller
        from hidden_attacks_policy import offers
        from benchmarks.misty_catastrophe_shortcircuit import policy

        class ArchivedParent:
            def __init__(self, row, info):
                self.row = row
                self.enum = SimpleNamespace(snapshot=SimpleNamespace(endpoint=row["endpoint"], digest=row["digest"]))
                legal = [chess.Move.from_uci(m) for m in info["legal"]]
                self.history = SimpleNamespace(legal_moves=lambda: legal, current=info["view"])

            def play(self, *args):
                self.own = chess.Move.from_uci(self.row["move"])
                self.decision = self.enum.snapshot, self.row["move"]
                return self.own, deepcopy(self.row)

        cases = []
        with patch.object(policy, "Controller", ArchivedParent):
            controller.install(False)
            assert policy.Controller is ArchivedParent
            controller.install()
            for source_path in source["sources"]:
                roster = read(ROOT/source_path)
                selected = {r["game"]: r for r in specimens[roster["id"]]}
                for game, info, row, expected in samples(roster, selected):
                    assert offers(row) == reference_offers(row)
                    subject = policy.Controller(row, info)
                    args = ([], info["clock"], 2.)
                    move, actual = subject.play(*args)
                    trace = actual.get("hiddenAttack") or {}
                    pair = trace.get("pair")
                    target = ranks[game]["higher"] if expected else row["move"]
                    assert pair == expected and move.uci() == target, (game, expected, trace)
                    assert subject.own == move and subject.decision == (subject.enum.snapshot, target)
                    assert subject.attack_used == bool(expected)
                    if expected:
                        original, repeated = subject.play(*args)
                        assert original.uci() == row["move"] and "hiddenAttack" not in repeated
                        subject.attack_used = False
                        # A finished native move consumes the entire available turn.
                        with patch.object(controller, "monotonic", side_effect=[0., 10., 10., 10.]):
                            retained, expired = subject.play(*args)
                        assert retained.uci() == row["move"] and expired["hiddenAttack"]["status"] == "deadline"
                        assert not subject.attack_used
                    cases.append(dict(game=game, pair=pair, chosen=target, original=row["move"]))
    changed = [r for r in cases if r["original"] != r["chosen"]]
    assert len(cases) == 137 and sum(bool(r["pair"]) for r in cases) == 16 and changed
    save(receipt, dict(passed=True, archiveSha256=sha(OUT), cases=len(cases), certified=16,
                       switched=len(changed), unchanged=len(cases)-len(changed), details=cases))


if __name__ == "__main__":
    with compute_slot("check packaged ranked attacks on recorded private histories"):
        qualify(read(Path(sys.argv[1])))
