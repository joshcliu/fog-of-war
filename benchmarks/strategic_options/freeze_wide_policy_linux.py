"""Pin Linux qualification inputs, including the exact frozen CPU inference model."""
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.strategic_options import qualify_wide_policy_linux,wide_policy_reuse,paired_width
from benchmarks.strategic_options.first_reply_study import BEAM,HERE,LIB,MODEL,RATES,WEIGHTS,compute_slot,model_paths,read,save,sha
from benchmarks.strategic_options.register_wide_policy_qualification import DESIGN


def main():
    d=read(DESIGN);local=ROOT/"results"/d["local"]
    cases=read(local/"fixtures.json")
    assert len(cases)>=8 and len({c["opening"] for c in cases})==len({c["seed"] for c in cases})==len(cases)
    relative=lambda p:str(p.resolve().relative_to(ROOT))
    cpp=LIB.with_suffix(".cpp")
    files={Path(__file__).resolve(),*HERE.glob("*.json"),ROOT/"benchmarks/plans/contextual-history-and-replies-2026-11-16-v1.json",
           ROOT/"benchmarks/contextual_search/history.cpp",ROOT/"native/belief.cpp",HERE/"first_reply.hpp",HERE/"wide_policy_reuse.hpp",
           WEIGHTS,cpp,RATES,MODEL,*model_paths(),local/"fixtures.json",local/"supply.json",ROOT/"scripts/remote_worker.py",ROOT/"scripts/remote_compute.py"}
    for m in list(sys.modules.values()):
        f=getattr(m,"__file__",None)
        if not f:continue
        p=Path(f).resolve()
        if p.suffix==".py" and p.is_relative_to(ROOT) and p.relative_to(ROOT).parts[0] in ("benchmarks","research","vendor","agent","reference","scripts"):
            files.add(p)
    pins={relative(f):sha(f) for f in sorted(files)}
    plan=dict(id=d["id"],output="results/"+d["id"],runner=relative(Path(qualify_wide_policy_linux.__file__)),
           python=".venv-attacker-v1/bin/python",fixtures=relative(local/"fixtures.json"),cpp=relative(cpp),model=relative(WEIGHTS),
           design=relative(DESIGN),hashes={k:v for k,v in pins.items() if not k.startswith("results/sketch5-")},
           remoteHashes={k:v for k,v in pins.items() if k.startswith("results/sketch5-")},registeredAt=datetime.now(timezone.utc).isoformat())
    target=ROOT/"benchmarks/plans"/(d["id"]+".json");assert not target.exists()
    save(target,plan)
    print("Pinned",len(files),"files and",len(cases),"independent cases")


if __name__=="__main__":
    with compute_slot("pin the independent Sketch5 private-policy qualification"):main()

