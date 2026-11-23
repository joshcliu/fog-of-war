"""Play the ordered, equal-cap private reply cache at unchanged search and clocks."""
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_clock_groups import field as common
from benchmarks.v7_geometry_cache.patch import cached
field,prior=common.field,common.prior

def build(source,out):
    src=out/"sources";shutil.copytree(source,src)
    path=src/"belief.cpp";text=cached(path.read_text())
    text=replace(text,"    U overflow_seed=0,overflow_updates=0;","    U geometry_cached_updates=0,geometry_reused_parents=0;\n    U overflow_seed=0,overflow_updates=0;")
    text=replace(text,"            replay_compatible_moves(pool,evidence,commit);","            ++pool.geometry_cached_updates;\n            replay_compatible_moves(pool,evidence,commit);")
    text=replace(text,"        if(mask.ready){","        if(mask.ready){\n            ++pool.geometry_reused_parents;")
    path.write_text(text)
    path=src/"brain.cpp";needle='                m.set("beliefSeconds",elapsed);'
    path.write_text(replace(path.read_text(),needle,'''                if(std::getenv("FOGITOS_GEOMETRY_CACHE")){
                    m.set("cachedGeometryUpdates",bot->belief.geometry_cached_updates);
                    m.set("reusedGeometryParents",bot->belief.geometry_reused_parents);
                }
'''+needle))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)

def command(p,s,side,out,dest):
    cmd=common.raw_command(p,s,side,out,dest)
    if side==s["color"] and s["arm"]=="challenger":cmd[cmd.index("FOGITOS_HIDDEN_MOBILITY=1")]="FOGITOS_GEOMETRY_CACHE=1"
    return cmd

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=field.read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(p["id"]):common.run(p,path,build,"reusedGeometryParents",__file__)
    elif sys.argv[2]=="--lane":
        with patch.object(prior.isolated_bank_study,"ObservedStops",prior.PatientStops):
            prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:common.play(p,Path(sys.argv[2]),command,("cachedGeometryUpdates","reusedGeometryParents"))
