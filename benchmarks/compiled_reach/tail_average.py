"""Offline fixed-tree comparison of two pure move readouts at identical downstream play."""
from pathlib import Path
import sys
import statistics
import json
from concurrent.futures import ProcessPoolExecutor

ROOT=Path(__file__).resolve().parents[2]
NATIVE=ROOT/'.build/misty-macos-private-castling-v1/native'
sys.path[:0]=[str(NATIVE),str(ROOT)]
from benchmarks.compute_slot import compute_slot
from benchmarks.readout_response.analysis import positive_tree
from benchmarks.submission_composition.study import read,save,sha
from research.sampled_solver.finite import Game
import fow_rust
import random

DESIGN=ROOT/'benchmarks/plans/root-policy-tail-diagnostic-rc1.json'


def run(path):
    tree=read(path)
    g=Game(positive_tree(tree,tree['weights']))
    rootids={g.nodes[n]['info'] for n in g.roots}
    assert len(rootids)==1
    info=rootids.pop()
    keys=g.infos[str(info)][1]
    # All saved search nodes are recreated, including zero-weight roots.
    seed=random.Random(115800001).getstate()[1]
    eng=fow_rust.EqEngine(list(seed[:624]),seed[624])
    seen=set()
    for i in range(len(tree['nodes'])):
        n=tree['nodes'][str(i)]
        assert eng.add_node(n['owner'],not n['keys'],0.,n['whiteValue'] or 0.,n['info'])==i
    for i in range(len(tree['nodes'])):
        n=tree['nodes'][str(i)]
        if n['keys']:
            eng.link_children(i,n['keys'],n['children'])
            if n['info'] not in seen:
                for key,value in zip(n['keys'],n['probabilities']):
                    eng.seed_regret(n['info'],key,value)
                seen.add(n['info'])
    side=tree['perspective']
    assert side==g.infos[str(info)][0]
    totals=[0.]*len(keys)
    argmax=lambda probs:min(range(len(keys)),key=lambda i:(-probs[i],keys[i]))
    leaders=set()
    for t in range(1,257):
        eng.equilibrium_pass_reach_weighted(tree['roots'],side,tree['weights'])
        if t>=129:
            probabilities=eng.current_strategy(info,keys)
            leaders.add(keys[argmax(probabilities)])
            totals=[s+p for s,p in zip(totals,probabilities)]
    final=argmax(probabilities)
    average=argmax(totals)
    profile={i:eng.current_strategy(int(i),menu) for i,(_,menu) in g.infos.items()}
    def score(choice):
        policy=dict(profile)
        policy[str(info)]=[float(j==choice) for j in range(len(keys))]
        return -g.best_response(policy,not side)[0]
    vf=score(final)
    va=score(average) if final!=average else vf
    return dict(path=str(path.relative_to(ROOT)),sha256=sha(path),tailLeaders=sorted(leaders),
                final=keys[final],average=keys[average],finalValue=vf,averageValue=va,gain=va-vf)


def main():
    cases=sorted((ROOT/'results/sketch5-readout-response-2026-11-12-v2').glob('*/tree.json'))
    other=sorted((ROOT/'results/sketch5-private-checkpoint-2026-11-12-v1').glob('*/tree.json'))
    assert len(cases)==8 and len(other)==6
    with ProcessPoolExecutor(8) as pool:
        rows=list(pool.map(run,cases+other))
    assert len({r['sha256'] for r in rows})==14
    changes=sum(r['final']!=r['average'] for r in rows)
    means=[statistics.mean(r['gain'] for r in group) for group in (rows[:8],rows[8:])]
    gain=statistics.mean(r['gain'] for r in rows)
    passed=changes>=4 and all(x>0 for x in means) and gain>=.02 and min(r['gain'] for r in rows)>=-.1
    out=dict(passed=passed,changed=changes,familyMeanGains=means,meanGain=gain,records=rows,
             planSha=sha(DESIGN),nativeSha=sha(next((NATIVE/'fow_rust').glob('*.so'))))
    save(ROOT/'results/root-policy-tail-diagnostic-rc1.json',out)
    print(json.dumps({k:v for k,v in out.items() if k!='records'}))


if __name__=='__main__':
    with compute_slot('exact graph best response for average vs final root action'):
        main()
