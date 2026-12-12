"""Run the identical fixed-work chess graph on one selected native wheel."""
from pathlib import Path
import hashlib
import json
import os
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(Path(sys.argv[1]).resolve()),str(ROOT)]
import fow_rust
from benchmarks.misty_counterfactual_repair.checks import native_oracle_checks, snapshot
from benchmarks.submission_composition.study import read, save


def setup(graph, reverse):
    seed=random.Random(115500001).getstate()[1]
    eng=fow_rust.EqEngine(list(seed[:624]),seed[624])
    nodes=graph['nodes']
    infos={}
    for index in range(len(nodes)):
        row=nodes[str(index)]
        assert eng.add_node(row['owner'], not row['keys'], 0., row['whiteValue'] or 0., row['info'])==index
    for index in range(len(nodes)):
        row=nodes[str(index)]
        if row['keys']:
            keys,children=row['keys'],row['children']
            if reverse and index%2:
                keys,children=keys[::-1],children[::-1]
            eng.link_children(index,keys,children)
            info=row['info']
            if info not in infos:
                for key,p in zip(row['keys'],row['probabilities']):
                    eng.seed_regret(info,key,p)
                infos[info]=(row['owner'],row['keys'])
    return eng,infos


def measure(case, reverse):
    graph=read(case)
    eng,infos=setup(graph,reverse)
    args=graph['roots'],graph['perspective'],graph['weights']
    hashes=[]
    for i in range(1,65):
        eng.equilibrium_pass_reach_weighted(*args)
        if i in (1,8,64):
            state=[snapshot(eng,infos),eng.root_node_values(args[0],args[1]),eng.root_child_values(args[0],args[1])]
            hashes.append(hashlib.sha256(json.dumps(state,sort_keys=True,allow_nan=False).encode()).hexdigest())
    before=time.perf_counter_ns()
    for _ in range(300):
        eng.equilibrium_pass_reach_weighted(*args)
    elapsed=time.perf_counter_ns()-before
    return dict(seconds=elapsed/1e9,hashes=hashes, cpu=sorted(os.sched_getaffinity(0)),nodes=len(graph['nodes']))


if __name__=='__main__':
    assert fow_rust.research_allocator()=='system'
    result=native_oracle_checks(115500001) if sys.argv[2]=='oracle' else measure(sys.argv[2],sys.argv[3]=='reverse')
    save(Path(sys.argv[4]),result)
