"""Freeze the tested lab worker, public origins and submitted v7 dependencies."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.prepare_defense import OUT, hash_file, read, save

HERE = Path(__file__).resolve().parent
name = "sketch5-v7-expert-choice-forks-2026-11-22-v1"
base = read(ROOT/"benchmarks/plans/sketch5-v7-fitted-clock-reserve-2026-11-22-v3.json")
plan = {key:base[key] for key in ("stockfish","modelPython","frozenExperiment","resources","remoteHashes")}
design = HERE/"expert_choice_forks_protocol.json"
roster = OUT/"expert-choice-forks-roster.json"
paths = [design, roster, HERE/"expert_choice_roster.py", HERE/"expert_choice_study.py",
         HERE/"build_expert_forks.py", HERE/"placement_snapshot.hpp", Path(__file__).resolve(),
         HERE/"expert_model_smoke.py", OUT/"expert-model-replay-smoke.json",
         ROOT/"benchmarks/v6_forced_pairs/pair.hpp", ROOT/"scripts/remote_compute.py", ROOT/"scripts/remote_worker.py"]
plan.update(id=name,output="results/"+name,design=str(design.relative_to(ROOT)),roster=str(roster.relative_to(ROOT)),
            hashes={str(f.relative_to(ROOT)):hash_file(f) for f in paths})
for path in plan["hashes"].keys() & plan["remoteHashes"].keys():
    assert plan["hashes"][path]==plan["remoteHashes"][path]
    del plan["remoteHashes"][path]
assert read(roster)["protocolHash"]==hash_file(design)
assert all(len(r["models"])==2 for r in read(OUT/"expert-model-replay-smoke.json")["rows"])
save(ROOT/"benchmarks/plans"/(name+".json"),plan)
