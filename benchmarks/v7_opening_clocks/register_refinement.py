"""Pin the timing test to the same submitted engines as the opening trial."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import read, save
from benchmarks.greek_gift_model.register_response import digest

here=Path(__file__).resolve().parent
design=here/"refinement_protocol.json"
p=read(design)
old=read(ROOT/"benchmarks/plans/sketch5-v7-d4-hidden-development-2026-11-22-v2.json")
for k in ("frozenExperiment","mistyArchive","reserveBrain","modelPython","remoteHashes","stockfish","resources"):
    p[k]=old[k]
p["output"]="results/"+p["id"]
p["resources"]=dict(p["resources"],maximumWorkers=48)
p["hashes"]={f:h for f,h in old["hashes"].items() if f in {
    "benchmarks/greek_gift_model/d4_allocation_study.py", "benchmarks/greek_gift_model/build_d4_allocation.py",
    "benchmarks/greek_gift_model/play_opening.py", "benchmarks/greek_gift_model/qualify_opening.py",
    "benchmarks/greek_gift_model/register_response.py", "benchmarks/v6_live_forks/controller.py",
    "benchmarks/submission_composition/study.py", "scripts/remote_compute.py", "scripts/remote_worker.py"
}}
for f in ("benchmarks/v6_streamed_search/matches.py", "benchmarks/v5_deadline_reserve/player.py",
          "benchmarks/v5_deadline_reserve/ablation.py","benchmarks/misty_thp/launch.py","benchmarks/paper_clock/study.py"):
    p["hashes"][f]=digest(ROOT/f)
for f in (design, here/"private_margin.hpp", here/"build_refinement.py", here/"refinement_contract.cpp",
          here/"refinement_study.py", Path(__file__).resolve()):
    p["hashes"][str(f.relative_to(ROOT))]=digest(f)
dest=ROOT/"benchmarks/plans"/(p["id"]+".json")
for other in dest.parent.glob("*.json"):
    if other!=dest:
        assert not any(str(p[k]) in other.read_text() for k in ("probeSeed","firstSeed","safetySeed"))
save(dest,p)
print(dest)
