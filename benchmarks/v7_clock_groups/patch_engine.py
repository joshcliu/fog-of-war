"""Build the private clock-set engine on the pinned v7 C++ source."""
from pathlib import Path
from benchmarks.v6_live_forks.controller import replace
HERE=Path(__file__).resolve().parent

def grouped(source,threshold=65536):
    source='#include <unordered_map>\n#include <cstdlib>\n'+source
    source=replace(source,'extern "C" {',(HERE/"grouped.inc").read_text()+'\nextern "C" {')
    marker="Evidence evidence(view,pool.side);bool enemy=pool.started&&!pool.pending;"
    return replace(source,marker,marker+f"""
        if(clock_groups_enabled() && seconds==0. && pool.overflow_sample){{
            if(enemy && pool.states.size()>={threshold})return observe_grouped(pool,evidence,pool.capacity+pool.capacity/2);
            if(!enemy && pool.states.size()>pool.capacity)return filter_large_own_observation(pool,evidence);
        }}""")
