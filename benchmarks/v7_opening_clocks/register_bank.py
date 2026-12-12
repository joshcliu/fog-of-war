"""Freeze the qualified reserve table, research worker and exact opposing artifacts."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import read, save
from benchmarks.greek_gift_model.register_response import digest

here = Path(__file__).resolve().parent
p = read(here / "bank_playing_protocol.json")
prior = read(ROOT / "benchmarks/plans/sketch5-v7-responsive-refinement-2026-11-22-v1.json")
for k in ("resources", "remoteHashes", "stockfish", "frozenExperiment", "modelPython", "mistyArchive", "reserveBrain"):
    p[k] = prior[k]
assert p["reserveBrain"] in p["remoteHashes"] and read(ROOT/p["calibrationResult"])["advance"]
p["output"] = "results/" + p["id"]
p["hashes"] = {k:h for k,h in prior["hashes"].items()
               if not k.startswith("benchmarks/v7_opening_clocks/")}
for f in ("bank_budget.hpp", "bank_playing_protocol.json", "bank_reserve_protocol.json", "build_bank.py",
          "bank_playing.py", "bank_reserve.py", "phase_profile.py", "register_bank.py"):
    p["hashes"][str((here/f).relative_to(ROOT))] = digest(here/f)
for f in (p["calibrationResult"], "benchmarks/greek_gift_model/collect_month.py", "benchmarks/greek_gift_model/prepare_defense.py"):
    p["hashes"][f] = digest(ROOT/f)
dest = ROOT / "benchmarks/plans" / (p["id"] + ".json")
for other in dest.parent.glob("*.json"):
    if other != dest:
        assert not any(str(p[k]) in other.read_text() for k in ("probeSeed", "safetySeed", "firstSeed"))
save(dest, p)
print(dest)
