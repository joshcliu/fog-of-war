"""Verify the exact opening predecessor for simulated Black-to-move roots."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_live_forks.controller import replace

def qualified_source():
    source=(ROOT/"benchmarks/v6_live_forks/ranking.hpp").read_text()
    return replace(source,"    if(path.empty()||ply(*path.back())!=0)return false;",
        """    if(path.empty())return false;
    static const State start=Pool(true,1).states.front();
    if(ply(*path.back())==1 && opening_witness(*path.back()).has_value())path.push_back(&start);
    if(ply(*path.back())!=0)return false;""")

def run():
    dest=ROOT/"results/local-v6-opening-witness-2026-11-20-v1"
    dest.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        (work/"ranking_checked.hpp").write_text(qualified_source())
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",BASE,"-I",work,HERE/"check.cpp","-o",work/"probe"],check=True)
        result=json.loads(subprocess.check_output([work/"probe"],text=True))
        result["hashes"]={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest()
                          for f in (HERE/"check.cpp",HERE/"qualify.py",HERE/"witness.hpp",ROOT/"benchmarks/v6_live_forks/ranking.hpp")}
        result["qualifiedRankingSha256"]=hashlib.sha256(qualified_source().encode()).hexdigest()
        (dest/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
        print(result)
if __name__=="__main__":
    with compute_slot("Local exact first-move predecessor regression"):run()
