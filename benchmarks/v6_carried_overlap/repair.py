"""Use the same counterfactual action values for both terms in a carried reach gift."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

from benchmarks.v6_carried_overlap import build as original, study
from benchmarks.v6_live_forks.controller import replace
from benchmarks.compute_slot import compute_slot

def stage(base,out):
    src=out/"sources"
    shutil.copytree(base,src)
    header=(original.HERE/"draft.hpp").read_text()
    header=replace(header,"    double baseline(Info& info,", """    double action(Info& info, size_t index, bool me, bool clear_opponent) const {
        const auto it=changed.find(&info);
        if(it!=changed.end())return it->second.utility[index];
        if(clear_opponent && info.player!=me)return 0.;
        return info.cf_values[index];
    }
    double baseline(Info& info,""")
    (src/"draft.hpp").write_text(header)
    search=src/"search.hpp"
    code=original.stage_search(search.read_text())
    code=replace(code,"baseline-info.cf_values[i]", "baseline-(writes?writes->action(info,i,me,paper_v2):info.cf_values[i])")
    search.write_text(code)
    brain=src/"brain.cpp"
    brain.write_text(original.stage_brain(brain.read_text()))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",brain,"-o",out/"brain"],check=True)
    contract=out/"gift-contract"
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",src,original.HERE/"gift_contract.cpp","-o",contract],check=True)
    result=subprocess.run([contract],check=True,capture_output=True,text=True)
    study.save(out/"gift-contract.json",dict(stdout=result.stdout))
    return out/"brain"


if __name__=="__main__":
    protocol=Path(sys.argv[1]).resolve()
    plan=json.loads(protocol.read_bytes())
    with compute_slot(plan["id"]):
        study.build=stage
        study.main(protocol,plan)

